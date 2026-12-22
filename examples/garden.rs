//! A garden by a pond, to try everything with the mouse: `cargo run --release --example garden`
//!
//! The tools are written on the screen. The camera goes along the ground with the arrows,
//! turns with the middle button of the mouse, or with the keys on both sides of W, and zooms
//! with the wheel, unless seeds are in hand.
//!
//! In the environment, for the pictures of the README, without any window:
//! - `SHOT=file.png` saves one picture and quits;
//! - `FILM=folder` starts from the bare meadow, gardens by itself, saves a picture for each
//!   frame there, and quits;
//! - `SIZE=1600x900`: of the pictures;
//! - `VIEW="x y z tx ty tz"`: the camera and what it looks at, in metres;
//! - `SUN="yaw elevation"`, in degrees.

use std::{collections::VecDeque, env, sync::Arc, time::Duration};

use bevy::{
    input::mouse::{AccumulatedMouseMotion, AccumulatedMouseScroll},
    prelude::*,
    render::view::screenshot::Screenshot,
    time::TimeUpdateStrategy,
};
use bevy_anime_terrain::prelude::*;
use bevy_garden::{ROW_STEP, prelude::*};

mod common;

/// The rows, from the front: what grows there, every how many holes, and how far back.
const ROWS: [(CropKind, usize, f32); 4] = [
    (CropKind::Carrot, 1, -1.5),
    (CropKind::Pumpkin, 3, -0.6),
    (CropKind::Tomato, 2, 0.6),
    (CropKind::Sunflower, 2, 1.8),
];
/// Holes in a row, and where it begins: at the channel that brings it the water.
const HOLES: usize = 13;
const LEFT: f32 = -1.8;
/// The middle of the pond, and how wide it is.
const POND: Vec2 = Vec2::new(1.6, -5.6);
const POND_RADIUS: Vec2 = Vec2::new(2.6, 3.1);
/// The channel leaves the rows here, for the pond.
const TO_THE_POND: f32 = 0.6;

/// Pictures a second of the film.
const FILM_RATE: f32 = 20.0;
/// Seconds before a single picture: the water has come to the end of the rows.
const SETTLED: f32 = 15.0;

fn main() -> AppExit {
    let film = env::var("FILM").is_ok();
    let pictures = film || env::var("SHOT").is_ok();
    let mut app = common::app(pictures);
    app.add_plugins(GardenPlugin)
        .insert_resource(Eye::from_env())
        .insert_resource(Script {
            steps: if film {
                demonstration()
            } else {
                already_grown()
            },
            began: None,
        })
        .add_systems(Startup, setup)
        .add_systems(Update, (move_eye, garden_alone, shoot).chain())
        .run()
}

/// The level of the pond. No higher than the garden, so that a furrow dug to the pond brings
/// its water there: it does not run uphill.
const WATER: f32 = -0.018;

/// Flat where the garden is and along its channel, a little higher around, a pond, then hills.
fn height(p: Vec2) -> f32 {
    let smooth = |from: f32, to: f32, v: f32| {
        let t = ((v - from) / (to - from)).clamp(0.0, 1.0);
        t * t * (3.0 - 2.0 * t)
    };
    // How far out of a rectangle.
    let out_of = |low: Vec2, high: Vec2| p.distance(p.clamp(low, high));
    let channel = LEFT - ROW_STEP;
    let rows = out_of(
        Vec2::new(ROWS[0].2, channel),
        Vec2::new(ROWS[3].2, hole(3, HOLES - 1).y),
    );
    let way = out_of(
        Vec2::new(TO_THE_POND, POND.y),
        Vec2::new(TO_THE_POND, channel),
    );
    let bank = 0.1 * smooth(0.3, 1.0, rows.min(way));
    let hills = smooth(8.0, 26.0, p.length())
        * (1.7 + 1.5 * (p.x * 0.11 + 0.6).sin() * (p.y * 0.09 + 1.0).cos());
    // Not too steep a bank, to dig up to the water.
    let pond = 1.5 * (1.0 - ((p - POND) / POND_RADIUS).length()).max(0.0);
    bank + hills - pond
}

fn setup(mut commands: Commands, mut images: ResMut<Assets<Image>>) {
    let mut style = common::style();
    if env::var("FILM").is_ok() {
        // No wind: a film where all the grass moves weighs three times more.
        style.wind_strength = 0.0;
        style.wind_flutter = 0.0;
        style.wind_shade = 0.0;
        style.wind_speed = 0.0;
    }
    commands.spawn((
        AnimeTerrain {
            size: Vec2::splat(100.0),
            seed: 4,
            height: HeightSource::Function(Arc::new(height)),
            water_level: Some(WATER),
            grass: GrassSource::Everywhere,
            layers: vec![
                common::grass(),
                ScatterLayer::flowers(),
                common::bushes(&[
                    Vec2::new(5.4, -2.6),
                    Vec2::new(6.4, 4.6),
                    Vec2::new(-2.0, -8.6),
                    Vec2::new(-1.0, 8.5),
                ]),
                common::pines(&[
                    Vec2::new(11.0, -6.0),
                    Vec2::new(14.5, 0.5),
                    Vec2::new(12.0, 7.5),
                    Vec2::new(19.0, -11.0),
                    Vec2::new(21.0, 5.0),
                ]),
            ],
            // Fine enough for the bank of the pond.
            cell_size: 0.25,
            ..default()
        },
        style,
    ));
    commands.spawn(common::sun());
    let pictures = env::var("FILM").is_ok() || env::var("SHOT").is_ok();
    let camera = common::camera(&mut commands, &mut images, pictures);
    // The mouse gardens through this camera, and the tools are written on the screen.
    if env::var("SHOT").is_err() {
        commands.entity(camera).insert(GardenCursor);
    }
}

/// What is done in the garden without the mouse, and after how many seconds.
#[derive(Resource)]
struct Script {
    steps: VecDeque<(f32, Step)>,
    /// When the terrain and the plants were ready.
    began: Option<f32>,
}

enum Step {
    /// The tool shown in hand.
    Take(Tool),
    Do(GardenAction),
}

fn hole(row: usize, i: usize) -> Vec2 {
    Vec2::new(ROWS[row].2, LEFT + i as f32 * ROW_STEP)
}

/// Holes to dig, each with the one before it: the channel first, along the rows then to the
/// pond, and the rows from it.
fn digging() -> Vec<GardenAction> {
    let mut digging = vec![];
    let mut line = |points: Vec<Vec2>, mut from: Option<Vec2>| {
        for at in points {
            digging.push(GardenAction::Dig { at, from });
            from = Some(at);
        }
    };
    for row in 0..ROWS.len() {
        line((0..HOLES).map(|i| hole(row, i)).collect(), None);
    }
    let channel = LEFT - ROW_STEP;
    let along = (0..12).map(|i| Vec2::new(ROWS[0].2 + i as f32 * ROW_STEP, channel));
    line(along.collect(), None);
    for (_, _, back) in ROWS {
        line(vec![Vec2::new(back, LEFT)], Some(Vec2::new(back, channel)));
    }
    // To the edge of the water, where no hole can be dug.
    let away = (1..8).map(|i| Vec2::new(TO_THE_POND, channel - i as f32 * ROW_STEP));
    line(away.collect(), Some(Vec2::new(TO_THE_POND, channel)));
    digging
}

/// What is sown in a row, and where.
fn seeds(row: usize) -> impl Iterator<Item = (usize, Vec2)> {
    (0..HOLES)
        .step_by(ROWS[row].1)
        .map(move |i| (i, hole(row, i)))
}

/// The garden to play in: dug, watered, with plants of all ages.
fn already_grown() -> VecDeque<(f32, Step)> {
    let mut script: VecDeque<_> = digging()
        .into_iter()
        .map(|dig| (0.0, Step::Do(dig)))
        .collect();
    for (row, &(kind, ..)) in ROWS.iter().enumerate() {
        for (i, at) in seeds(row) {
            let growth = (1.9 - i as f32 * 0.14).clamp(0.0, 1.0);
            script.push_back((0.1, Step::Do(GardenAction::Sow { at, kind, growth })));
        }
    }
    script
}

/// From the meadow to the harvest.
fn demonstration() -> VecDeque<(f32, Step)> {
    let mut script = VecDeque::new();
    let mut now = 0.4;
    let mut then = |after: f32, step: Step| {
        now += after;
        script.push_back((now, step));
    };
    then(0.0, Step::Take(Tool::Trowel));
    for dig in digging() {
        then(0.03, Step::Do(dig));
    }
    for (row, &(kind, ..)) in ROWS.iter().enumerate() {
        then(0.1, Step::Take(Tool::Seeds(kind)));
        for (_, at) in seeds(row) {
            let growth = 0.0;
            then(0.04, Step::Do(GardenAction::Sow { at, kind, growth }));
        }
    }
    then(0.2, Step::Take(Tool::WateringCan));
    for row in 0..ROWS.len() {
        for i in [2, 5, 8, 11] {
            then(0.06, Step::Do(GardenAction::Water(hole(row, i))));
        }
    }
    for day in 0..7 {
        then(0.45, Step::Do(GardenAction::Sleep));
        // The water of the pond is still on its way to the end of the rows.
        if day < 4 {
            for row in 0..ROWS.len() {
                then(0.01, Step::Do(GardenAction::Water(hole(row, 8))));
                then(0.01, Step::Do(GardenAction::Water(hole(row, 11))));
            }
        }
    }
    then(1.2, Step::Take(Tool::Hands));
    for row in 0..ROWS.len() {
        for (_, at) in seeds(row) {
            then(0.06, Step::Do(GardenAction::Harvest(at)));
        }
    }
    then(1.6, Step::Take(Tool::Trowel));
    script
}

/// Does what the script says, once the terrain and the plants are ready.
fn garden_alone(
    mut commands: Commands,
    mut script: ResMut<Script>,
    mut tool: ResMut<Tool>,
    mut actions: MessageWriter<GardenAction>,
    time: Res<Time>,
    terrains: Query<(), With<TerrainData>>,
    first: Query<(Entity, Has<Mesh3d>), With<Crop>>,
) {
    if terrains.is_empty() {
        return;
    }
    let Some(began) = script.began else {
        // The models are loaded once a plant is seen: a first one, far behind the camera.
        match first.iter().next() {
            None => {
                commands.spawn((
                    Crop {
                        kind: CropKind::Carrot,
                        growth: 0.0,
                        seed: 0,
                    },
                    Transform::from_xyz(-50.0, 0.0, 0.0),
                    Visibility::default(),
                ));
            }
            Some((_, false)) => {}
            Some((plant, true)) => {
                commands.entity(plant).despawn();
                script.began = Some(time.elapsed_secs());
            }
        }
        return;
    };
    let now = time.elapsed_secs() - began;
    while let Some((_, step)) = script.steps.pop_front_if(|(when, _)| *when <= now) {
        match step {
            Step::Take(taken) => *tool = taken,
            Step::Do(action) => {
                actions.write(action);
            }
        }
    }
}

/// Without a window: one picture, or one for each frame of the film; then, once they are
/// saved, leaves.
fn shoot(
    mut commands: Commands,
    picture: Option<Res<common::Picture>>,
    script: Res<Script>,
    saving: Query<(), With<Screenshot>>,
    mut clock: ResMut<TimeUpdateStrategy>,
    mut frame: Local<u32>,
    mut exit: MessageWriter<AppExit>,
) {
    let Some(picture) = picture.filter(|_| script.began.is_some()) else {
        return;
    };
    *clock = TimeUpdateStrategy::ManualDuration(Duration::from_secs_f32(1.0 / FILM_RATE));
    *frame += 1;
    if let Ok(folder) = env::var("FILM")
        && !script.steps.is_empty()
    {
        picture.save(&mut commands, format!("{folder}/{:04}.png", *frame));
    } else if let Ok(path) = env::var("SHOT")
        && *frame <= (SETTLED * FILM_RATE) as u32
    {
        if *frame == (SETTLED * FILM_RATE) as u32 {
            picture.save(&mut commands, path);
        }
    } else if saving.is_empty() {
        exit.write(AppExit::Success);
    }
}

/// Where the camera looks, from how far, and which way.
#[derive(Resource)]
struct Eye {
    target: Vec3,
    distance: f32,
    yaw: f32,
    pitch: f32,
}

impl Eye {
    fn from_env() -> Self {
        let view = [-5.6, 3.4, 0.6, 0.5, 0.35, -0.5];
        let [x, y, z, tx, ty, tz] = common::numbers("VIEW").unwrap_or(view);
        let target = Vec3::new(tx, ty, tz);
        let away = Vec3::new(x, y, z) - target;
        Self {
            target,
            distance: away.length(),
            yaw: away.x.atan2(away.z),
            pitch: (away.y / away.length()).asin(),
        }
    }
}

#[allow(clippy::too_many_arguments)]
fn move_eye(
    mut eye: ResMut<Eye>,
    mut camera: Single<&mut Transform, With<Camera3d>>,
    terrain: Option<Single<&TerrainData>>,
    tool: Res<Tool>,
    keys: Res<ButtonInput<KeyCode>>,
    buttons: Res<ButtonInput<MouseButton>>,
    motion: Res<AccumulatedMouseMotion>,
    scroll: Res<AccumulatedMouseScroll>,
    time: Res<Time>,
) {
    let axis = |plus, minus| f32::from(keys.pressed(plus)) - f32::from(keys.pressed(minus));
    let step = Vec3::new(
        axis(KeyCode::ArrowRight, KeyCode::ArrowLeft),
        0.0,
        axis(KeyCode::ArrowDown, KeyCode::ArrowUp),
    );
    if let Some(terrain) = terrain.filter(|_| step != Vec3::ZERO) {
        let along = Quat::from_rotation_y(eye.yaw) * step.normalize();
        let speed = eye.distance * time.delta_secs();
        eye.target += along * speed;
        eye.target.y = terrain.height_at(eye.target.xz()) + 0.35;
    }
    eye.yaw += axis(KeyCode::KeyE, KeyCode::KeyQ) * 1.2 * time.delta_secs();
    if buttons.pressed(MouseButton::Middle) {
        eye.yaw -= motion.delta.x * 0.005;
        eye.pitch = (eye.pitch + motion.delta.y * 0.005).clamp(0.05, 1.5);
    }
    // With seeds in hand, the wheel takes the next ones.
    if !matches!(*tool, Tool::Seeds(_)) {
        let zoom = 1.0 - scroll.delta.y.clamp(-3.0, 3.0) * 0.1;
        eye.distance = (eye.distance * zoom).clamp(1.5, 40.0);
    }
    let rotation = Quat::from_euler(EulerRot::YXZ, eye.yaw, -eye.pitch, 0.0);
    **camera = Transform::from_translation(eye.target + rotation * Vec3::Z * eye.distance)
        .with_rotation(rotation);
}
