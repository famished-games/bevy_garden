//! The nursery: every plant at every stage, side by side, among the grass, the bushes and the
//! pines of the terrain, to judge the models without playing.
//!
//! One row per kind, from the front: carrots, pumpkins, tomatoes, then sunflowers. In a row,
//! from left to right: the sprouts, the young, the grown and the ripe plants, three variants
//! of each. Behind them on the left, four ripe plants in the shade of a board. The sun comes
//! from the left, a little from behind the camera.
//!
//! `cargo run --release --example nursery` opens a window, the camera turning slowly around.
//! In the environment:
//! - `SHOT=file.png` saves one picture and quits, without any window;
//! - `SIZE=1600x900`: of the picture;
//! - `VIEW`: `wide`, `low`, `shade`; a row: `carrot`, `tomato`, `pumpkin`, `sunflower`; a
//!   plant: `carrot_ripe`, `tomato_young`..., or one of its variants: `carrot_ripe_0`; or
//!   `"x y z tx ty tz"`, the camera and what it looks at, in metres. The rows before the one
//!   looked at are left out, not to hide it;
//! - `SUN="yaw elevation"`, in degrees: "-150 14" by default;
//! - `MODELS=folder`: reads the models there, rather than those of the crate;
//! - `SHOT_AFTER`: frames drawn before the picture, once the plants are there: 50, for the
//!   water to come all along the rows; without it, 4 are enough.

use std::{env, f32::consts::TAU, sync::Arc, time::Duration};

use bevy::{prelude::*, render::view::screenshot::ScreenshotCaptured, time::TimeUpdateStrategy};
use bevy_anime_terrain::prelude::*;
use bevy_garden::{ROW_STEP, prelude::*};

mod common;

/// The rows, from the front to the back: what grows there, how far back, and in which holes,
/// three plants for each stage.
const ROWS: [(CropKind, f32, [i32; 12]); 4] = [
    (
        CropKind::Carrot,
        -2.0,
        [0, 1, 2, 4, 5, 6, 8, 10, 12, 14, 16, 18],
    ),
    (
        CropKind::Pumpkin,
        -0.7,
        [0, 1, 2, 5, 7, 9, 12, 15, 18, 21, 25, 29],
    ),
    (
        CropKind::Tomato,
        0.6,
        [0, 1, 2, 5, 7, 9, 12, 15, 18, 21, 24, 27],
    ),
    (
        CropKind::Sunflower,
        1.9,
        [0, 1, 2, 5, 7, 9, 12, 15, 18, 21, 24, 27],
    ),
];
/// The row in the shade: how far back and how far left it begins, and what grows in which
/// holes.
const SHADE: Vec2 = Vec2::new(4.5, -5.4);
const SHADED: [(CropKind, i32); 4] = [
    (CropKind::Sunflower, 1),
    (CropKind::Tomato, 4),
    (CropKind::Pumpkin, 7),
    (CropKind::Carrot, 11),
];
/// Where bushes and pines stand, to compare.
const BUSHES: [Vec2; 3] = [
    Vec2::new(5.6, 3.6),
    Vec2::new(9.0, -0.5),
    Vec2::new(-1.0, 9.0),
];
const PINES: [Vec2; 4] = [
    Vec2::new(14.0, -7.0),
    Vec2::new(17.0, 1.5),
    Vec2::new(24.0, 5.0),
    Vec2::new(19.0, 11.0),
];

/// Seconds that pass in a frame, for a picture.
const STEP: f64 = 0.25;
/// Frames before the picture: the water has come (9 m at 0.9 m/s), the shadows are there.
const FRAMES: u32 = 50;
/// Frames to wait for the plants.
const PATIENCE: u32 = 1500;

/// The view of the camera, up and down: Bevy's.
const FOV: f32 = std::f32::consts::FRAC_PI_4;

fn main() -> AppExit {
    let mut app = common::app(env::var("SHOT").is_ok());
    if let Ok(folder) = env::var("MODELS") {
        app.insert_resource(CropModels(folder.replace('\\', "/")));
    }
    app.add_plugins(GardenPlugin)
        // Always the same day: nothing grows.
        .insert_resource(GardenSettings {
            day_length: None,
            terrain_water: false,
            ..default()
        })
        .insert_resource(View::from_env())
        .add_systems(Startup, setup)
        .add_systems(Update, (plant, turn, shoot))
        .run()
}

/// Flat where the plants are, then rolling a little.
fn height(p: Vec2) -> f32 {
    let away = ((p.length() - 9.0) / 14.0).clamp(0.0, 1.0);
    let away = away * away * (3.0 - 2.0 * away);
    away * (0.5 + 1.1 * (p.x * 0.13).sin() * (p.y * 0.11 + 1.0).cos())
}

fn terrain() -> AnimeTerrain {
    AnimeTerrain {
        size: Vec2::splat(80.0),
        seed: 9,
        height: HeightSource::Function(Arc::new(height)),
        grass: GrassSource::Everywhere,
        layers: vec![
            common::grass(),
            ScatterLayer::flowers(),
            common::bushes(&BUSHES),
            common::pines(&PINES),
        ],
        cell_size: 1.0,
        map_texel: 0.5,
        chunk_size: 16.0,
        ..default()
    }
}

fn setup(
    mut commands: Commands,
    mut images: ResMut<Assets<Image>>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
) {
    let style = common::style();
    let to_sun = style.sun_rotation() * Vec3::Z;
    commands.spawn((terrain(), style));
    commands.spawn(common::sun());
    common::camera(&mut commands, &mut images, env::var("SHOT").is_ok());

    // The shade: a board between the sun and the middle of its row, out of the pictures.
    let middle = Vec3::new(SHADE.x, 0.9, SHADE.y + 6.0 * ROW_STEP);
    commands.spawn((
        Mesh3d(meshes.add(Cuboid::new(3.4, 3.4, 0.1))),
        MeshMaterial3d(materials.add(StandardMaterial::default())),
        Transform::from_translation(middle + to_sun * 12.0).looking_to(to_sun, Vec3::Y),
    ));
}

/// Where a row begins: its middle is at 0.
fn left_of(holes: [i32; 12]) -> f32 {
    -0.5 * holes[11] as f32 * ROW_STEP
}

/// Once the terrain is there: digs the rows, brings the water, and sets the plants in them.
fn plant(
    mut commands: Commands,
    terrains: Query<(&TerrainData, &GlobalTransform)>,
    view: Res<View>,
    mut actions: MessageWriter<GardenAction>,
    mut done: Local<bool>,
) {
    let Some((data, place)) = terrains.iter().next().filter(|_| !*done) else {
        return;
    };
    *done = true;

    // A row of holes joined by a furrow, always wet.
    let mut dig = |back: f32, left: f32, last: i32| {
        actions.write(GardenAction::Source {
            at: Vec2::new(back, left - 0.42),
            head: 0.25,
        });
        let mut from = None;
        for i in 0..=last {
            let at = Vec2::new(back, left + i as f32 * ROW_STEP);
            actions.write(GardenAction::Dig { at, from });
            // The earth is worked wider around what was once sown: a seed, pulled out at once.
            actions.write(GardenAction::Sow {
                at,
                kind: CropKind::Carrot,
                growth: 0.0,
            });
            actions.write(GardenAction::Clear(at));
            from = Some(at);
        }
    };
    let mut grow = |kind: CropKind, stage: usize, variant: usize, at: Vec2| {
        // At the end of its stage: a plant is smaller when it begins.
        let growth = [0.249, 0.599, 0.999, 1.0][stage];
        // The seed chooses the variant, and turns the plant.
        let turned = (at.x * 7.3 + at.y * 3.1).rem_euclid(1.0) * 2000.0;
        let seed = turned as u32 * 3 + variant as u32;
        let ground = data.height_at(at) - 0.02;
        commands.spawn((
            Crop { kind, growth, seed },
            Transform::from_translation(place.transform_point(Vec3::new(at.x, ground, at.y))),
            Visibility::default(),
        ));
    };

    for (kind, back, holes) in ROWS {
        dig(back, left_of(holes), holes[11]);
        if back >= view.from_row {
            for (i, hole) in holes.into_iter().enumerate() {
                let at = Vec2::new(back, left_of(holes) + hole as f32 * ROW_STEP);
                grow(kind, i / 3, i % 3, at);
            }
        }
    }
    dig(SHADE.x, SHADE.y, 12);
    for (kind, hole) in SHADED {
        grow(kind, 3, 0, SHADE + Vec2::Y * hole as f32 * ROW_STEP);
    }
}

/// Where the camera is, and what it looks at.
#[derive(Resource)]
struct View {
    /// `None`: it turns around.
    fixed: Option<[Vec3; 2]>,
    /// No plants before this row.
    from_row: f32,
}

impl View {
    fn from_env() -> Self {
        let name = env::var("VIEW").unwrap_or_default();
        let fixed = match name.as_str() {
            "" if env::var("SHOT").is_err() => None,
            // As the garden is seen when gardening: 40 degrees down.
            "wide" | "" => Some([Vec3::new(-7.4, 6.6, 0.0), Vec3::new(0.0, 0.2, 0.0)]),
            "low" => Some([Vec3::new(-5.2, 0.8, -1.2), Vec3::new(2.0, 0.85, 1.0)]),
            "shade" => Some([Vec3::new(-0.4, 2.6, -9.0), Vec3::new(4.6, 0.6, -3.2)]),
            _ => match common::numbers("VIEW") {
                Some([x, y, z, tx, ty, tz]) => Some([Vec3::new(x, y, z), Vec3::new(tx, ty, tz)]),
                None => {
                    return Self::on_plants(&name).unwrap_or_else(|| {
                        // Before the log is there.
                        eprintln!("ERROR nursery: no view is called {name:?}");
                        std::process::exit(2);
                    });
                }
            },
        };
        Self {
            fixed,
            from_row: f32::NEG_INFINITY,
        }
    }

    /// A row, or a plant.
    fn on_plants(name: &str) -> Option<Self> {
        let mut words = name.split('_');
        let kind = words.next()?;
        let (kind, back, holes) = ROWS
            .into_iter()
            .find(|row| format!("{:?}", row.0).eq_ignore_ascii_case(kind))?;
        let fixed = if let Some(stage) = words.next() {
            let stage = Stage::ALL
                .into_iter()
                .find(|s| format!("{s:?}").eq_ignore_ascii_case(stage))?;
            let variant: usize = words.next().unwrap_or("1").parse().ok()?;
            let hole = *holes.chunks(3).nth(stage as usize)?.get(variant)?;
            let z = left_of(holes) + hole as f32 * ROW_STEP;
            let tall = kind.height(stage);
            let far = tall * 1.7 + 0.28;
            [
                Vec3::new(back - far, tall * 0.6 + far * 0.4, z),
                Vec3::new(back, tall * 0.48, z),
            ]
        } else {
            // The whole row, from the height of the eyes.
            let [width, height] = common::size();
            let half = 0.35 - left_of(holes);
            let tall = kind.height(Stage::Ripe);
            let slope = (FOV * 0.5).tan();
            let far = (half / (slope * width / height)).max(tall * 0.75 / slope) + 0.3;
            [
                Vec3::new(back - far, 1.7, 0.0),
                Vec3::new(back, tall * 0.42, 0.0),
            ]
        };
        Some(Self {
            fixed: Some(fixed),
            from_row: back,
        })
    }
}

fn turn(mut camera: Single<&mut Transform, With<Camera3d>>, view: Res<View>, time: Res<Time>) {
    let [eye, target] = view.fixed.unwrap_or_else(|| {
        // From the front first.
        let around = (0.75 + time.elapsed_secs() / 90.0) * TAU;
        let eye = Vec3::new(around.sin() * 8.5, 4.2, around.cos() * 8.5);
        [eye, Vec3::new(0.4, 0.4, 0.0)]
    });
    **camera = Transform::from_translation(eye).looking_at(target, Vec3::Y);
}

/// Once the plants have their meshes, and the water has come to them.
fn shoot(
    mut commands: Commands,
    picture: Option<Res<common::Picture>>,
    crops: Query<Has<Mesh3d>, With<Crop>>,
    mut time: ResMut<TimeUpdateStrategy>,
    mut frames: Local<u32>,
    mut waited: Local<u32>,
    mut exit: MessageWriter<AppExit>,
) {
    let Some(picture) = picture.filter(|_| !crops.is_empty()) else {
        return;
    };
    if crops.iter().any(|mesh| !mesh) {
        *waited += 1;
        if *waited == PATIENCE {
            error!("nursery: plants are missing, no picture");
            exit.write(AppExit::error());
        }
        return;
    }
    *time = TimeUpdateStrategy::ManualDuration(Duration::from_secs_f64(STEP));
    *frames += 1;
    let after = env::var("SHOT_AFTER").ok().and_then(|f| f.parse().ok());
    if *frames == after.unwrap_or(FRAMES) {
        let path = env::var("SHOT").unwrap_or_default();
        picture.save(&mut commands, path).observe(
            |_: On<ScreenshotCaptured>, mut exit: MessageWriter<AppExit>| {
                exit.write(AppExit::Success);
            },
        );
    }
}
