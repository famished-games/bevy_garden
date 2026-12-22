//! Gardening on a [`bevy_anime_terrain`] terrain.
//!
//! With a trowel one digs holes in the ground, anywhere there is grass or earth, one by one
//! or in rows that follow the hand, joined by furrows. A seed goes in a hole; what grows there
//! grows a stage each morning after a day it was watered, and once ripe is harvested.
//!
//! Water runs along the furrows: poured into a hole, on to those not above it; from a source,
//! a well or the water of the terrain, to every hole of the rows dug to it that lie below its
//! level, which then stay wet.
//!
//! The game says what to do with [`GardenAction`] messages, at points of the terrain, and
//! hears what happened in [`GardenEvent`] ones, for its sounds. Add [`GardenCursor`] to a
//! camera for the mouse and the keys of [`input`] to send them.

use bevy::{
    asset::embedded_asset, light::NotShadowCaster, platform::collections::HashMap, prelude::*,
};
use bevy_anime_terrain::prelude::*;

mod beds;
mod clearing;
mod crops;
mod feel;
pub mod input;
mod models;
mod paint;
mod palette;
mod soil;
mod water;

pub use crops::{CropKind, Stage};
pub use feel::GardenEvent;
pub use input::{GardenCursor, Tool};
pub use models::CropModels;

/// Distance between the holes of a row, in metres.
pub const ROW_STEP: f32 = 0.3;
/// Holes closer than this are one: a new one is not dug.
pub const HOLE_SPACING: f32 = 0.22;
/// How far from a point a hole is found, to sow it, harvest it or fill it.
pub const REACH: f32 = 0.3;
/// No grass grows this close to a hole, in metres.
pub const HOLE_CLEARING: f32 = 0.5;
/// Nor this close to a plant: it stands alone on bare earth, easy to see.
pub const CROP_CLEARING: f32 = 1.0;
/// The watering can wets the holes this close.
pub const WATERING: f32 = 0.55;
/// Water poured from the can runs on along the furrows this far at most, in metres.
pub const POURED_REACH: f32 = 2.5;
/// A source feeds the holes this close to it.
pub const SOURCE_REACH: f32 = 0.5;
/// The hour the day begins: what was watered the day before grows then.
pub const DAWN: f32 = 6.0;

pub mod prelude {
    pub use crate::{
        Crop, CropKind, CropModels, GardenAction, GardenClock, GardenCursor, GardenEvent,
        GardenPlugin, GardenSettings, Harvest, Stage, Tool,
    };
}

pub struct GardenPlugin;

impl Plugin for GardenPlugin {
    fn build(&self, app: &mut App) {
        embedded_asset!(app, "shaders/crop.wesl");
        embedded_asset!(app, "models/carrot.glb");
        embedded_asset!(app, "models/tomato.glb");
        embedded_asset!(app, "models/pumpkin.glb");
        embedded_asset!(app, "models/sunflower.glb");
        app.add_plugins(MaterialPlugin::<paint::CropMaterial>::default())
            .add_message::<GardenAction>()
            .add_message::<GardenEvent>()
            .init_resource::<Garden>()
            .init_resource::<GardenSettings>()
            .init_resource::<GardenClock>()
            .init_resource::<Harvest>()
            .init_resource::<CropModels>()
            .add_systems(Startup, (soil::make_soil, models::load))
            .add_systems(
                Update,
                (
                    find_terrain,
                    palette::find_palette,
                    soil::paint_water,
                    paint::follow_style,
                    crops::make_looks.run_if(resource_exists::<models::Files>),
                    feel::make_bits,
                    act,
                    water::irrigate,
                    water::arrive,
                    pass_time,
                    beds::follow_wet,
                    beds::build,
                    water::show,
                    crops::show,
                    crops::pose,
                    feel::react,
                    feel::fly_bits,
                    feel::sparkle,
                    feel::float_labels,
                )
                    .chain(),
            )
            .add_plugins(input::GardenInputPlugin);
    }
}

/// What to do at a point of the terrain, local to it (as [`TerrainData`]).
#[derive(Message, Clone, Copy, Debug)]
pub enum GardenAction {
    /// Digs a hole; `from`: the hole before it in a row, joined to it by a furrow. At a hole
    /// already there, only joins it to `from`.
    Dig { at: Vec2, from: Option<Vec2> },
    /// Sows the nearest empty hole; `growth` from 0, a seed, to 1, ripe.
    Sow {
        at: Vec2,
        kind: CropKind,
        growth: f32,
    },
    /// Wets the holes around; the water runs on along their furrows.
    Water(Vec2),
    /// Picks the nearest ripe plant.
    Harvest(Vec2),
    /// Pulls the nearest plant out, or else fills the nearest hole in: the grass comes back.
    Clear(Vec2),
    /// Water comes up at a point, as from a well, a cistern or a spring, `head` metres above
    /// the ground there: it runs along the furrows of the holes near it to every hole below
    /// that level, and keeps them wet. A little basin of stones is shown there.
    Source { at: Vec2, head: f32 },
    /// To bed: it is the next morning.
    Sleep,
}

#[derive(Resource, Clone, Debug)]
pub struct GardenSettings {
    /// Garden seconds in one second: the days go this much faster.
    pub speed: f32,
    /// Seconds of a garden day; `None`: days pass only with [`GardenAction::Sleep`].
    pub day_length: Option<f32>,
    /// The water of the terrain feeds the furrows dug to it, as a source. Not if it is the
    /// sea.
    pub terrain_water: bool,
}

impl Default for GardenSettings {
    fn default() -> Self {
        Self {
            speed: 1.0,
            day_length: Some(360.0),
            terrain_water: true,
        }
    }
}

/// The day of the garden, and the time in it.
#[derive(Resource, Clone, Copy, Debug)]
pub struct GardenClock {
    /// From 1.
    pub day: u32,
    /// Hours since dawn, from 0 to 24.
    pub since_dawn: f32,
}

impl Default for GardenClock {
    fn default() -> Self {
        Self {
            day: 1,
            since_dawn: 0.0,
        }
    }
}

impl GardenClock {
    /// From 0 to 24.
    pub fn hour(&self) -> f32 {
        (DAWN + self.since_dawn) % 24.0
    }
}

/// What has been harvested, by kind.
#[derive(Resource, Default, Debug)]
pub struct Harvest(pub HashMap<CropKind, u32>);

/// A hole in the ground.
#[derive(Clone, Debug)]
pub struct Hole {
    /// Local to the terrain.
    pub at: Vec2,
    /// From 1, just watered, down to a little above 0 as the day goes; 0: not watered since
    /// dawn. What grows in it grows at the next dawn if it is above 0.
    pub moisture: f32,
    /// Fed by a source, along the furrows: wet all day, every day.
    pub irrigated: bool,
    pub crop: Option<Entity>,
    /// How far around it the grass has been pulled up: wider once something was sown in it.
    pub(crate) clearing: f32,
    /// The water standing in it, shown.
    pub(crate) water: Entity,
    pub(crate) flood: f32,
    /// Seconds the poured water still stands in it.
    pub(crate) standing: f32,
}

/// A furrow between two holes, along which water runs.
#[derive(Clone, Debug)]
pub struct Furrow {
    /// Where the two holes are.
    pub ends: [Vec2; 2],
    pub(crate) water: Entity,
    /// How much of it the water covers, from the end it came from.
    pub(crate) fill: f32,
    pub(crate) filling: Option<water::Filling>,
    pub(crate) from_first: bool,
    pub(crate) standing: f32,
}

impl Furrow {
    pub fn length(&self) -> f32 {
        self.ends[0].distance(self.ends[1])
    }
}

/// Where water comes up.
#[derive(Clone, Debug)]
pub struct Source {
    pub at: Vec2,
    /// Metres above the ground there: the level it runs to.
    pub head: f32,
    pub entity: Entity,
}

/// The holes, their furrows, the sources, and the terrain they are in.
#[derive(Resource, Default)]
pub struct Garden {
    pub holes: Vec<Hole>,
    pub furrows: Vec<Furrow>,
    pub sources: Vec<Source>,
    terrain: Option<Entity>,
    /// Water on its way to a hole.
    pub(crate) waves: Vec<water::Wave>,
    /// The furrows or the sources changed: what is irrigated is found again.
    pub(crate) changed: bool,
    /// The earth, drawn.
    pub(crate) beds: beds::Beds,
    /// The grass there was before the garden.
    pub(crate) meadow: clearing::Meadow,
}

impl Garden {
    pub fn terrain(&self) -> Option<Entity> {
        self.terrain
    }

    /// The nearest hole within `reach` of a point that passes `test`.
    pub fn nearest(&self, at: Vec2, reach: f32, test: impl Fn(&Hole) -> bool) -> Option<usize> {
        self.holes
            .iter()
            .enumerate()
            .filter(|(_, hole)| hole.at.distance(at) <= reach && test(hole))
            .min_by(|(_, a), (_, b)| a.at.distance(at).total_cmp(&b.at.distance(at)))
            .map(|(index, _)| index)
    }

    /// The hole at a point, exactly.
    pub fn hole_at(&self, at: Vec2) -> Option<usize> {
        self.holes
            .iter()
            .position(|hole| hole.at.distance(at) < 0.001)
    }

    /// Whether two holes are joined by a furrow.
    pub fn joined(&self, a: Vec2, b: Vec2) -> bool {
        self.furrows.iter().any(|furrow| {
            let [p, q] = furrow.ends;
            (p.distance(a) < 0.001 && q.distance(b) < 0.001)
                || (p.distance(b) < 0.001 && q.distance(a) < 0.001)
        })
    }

    /// Whether a hole can be dug at a point: on grass or earth, not too steep, out of the
    /// water, off the roads, and not on another hole or a source.
    pub fn can_dig(&self, data: &TerrainData, at: Vec2) -> bool {
        data.contains(at)
            && !data.is_water(at)
            && !data.is_road(at)
            && data.normal_at(at).y > 0.85
            && matches!(data.surface_at(at), Surface::Grass | Surface::Dirt)
            && self
                .holes
                .iter()
                .all(|hole| hole.at.distance(at) >= HOLE_SPACING)
            && self
                .sources
                .iter()
                .all(|source| source.at.distance(at) >= 0.32)
    }

    /// Whether a seed of a kind can go in a hole: empty, and room enough around it.
    pub fn can_sow(&self, index: usize, kind: CropKind, crops: &Query<&mut Crop>) -> bool {
        let hole = &self.holes[index];
        hole.crop.is_none()
            && self.holes.iter().all(|other| {
                let Some(crop) = other.crop.and_then(|crop| crops.get(crop).ok()) else {
                    return true;
                };
                let room = kind.spacing().max(crop.kind.spacing());
                other.at.distance(hole.at) >= room - 0.02
            })
    }
}

/// What grows in a hole.
#[derive(Component, Debug)]
pub struct Crop {
    pub kind: CropKind,
    /// From 0, a seed, to 1, ripe.
    pub growth: f32,
    /// For its shape and the way it faces: each plant its own.
    pub seed: u32,
}

impl Crop {
    pub fn stage(&self) -> Stage {
        Stage::of(self.growth)
    }

    /// Mornings still to come before it is ripe, if watered each day.
    pub fn days_left(&self) -> u32 {
        ((1.0 - self.growth) * self.kind.days() as f32 - 0.01)
            .ceil()
            .max(0.0) as u32
    }
}

fn find_terrain(mut garden: ResMut<Garden>, terrains: Query<Entity, With<TerrainData>>) {
    if garden
        .terrain
        .is_none_or(|terrain| terrains.get(terrain).is_err())
    {
        garden.terrain = terrains.iter().next();
    }
}

#[allow(clippy::too_many_arguments)]
pub(crate) fn act(
    mut commands: Commands,
    mut actions: MessageReader<GardenAction>,
    mut events: MessageWriter<GardenEvent>,
    mut garden: ResMut<Garden>,
    mut clock: ResMut<GardenClock>,
    mut terrains: Query<(&mut TerrainData, &GlobalTransform)>,
    mut crops: Query<&mut Crop>,
    mut harvest: ResMut<Harvest>,
    mut meshes: ResMut<Assets<Mesh>>,
    soil: Res<soil::Soil>,
    time: Res<Time>,
    mut planted: Local<u32>,
) {
    let Some(terrain) = garden.terrain else {
        actions.clear();
        return;
    };
    let Ok((mut data, place)) = terrains.get_mut(terrain) else {
        return;
    };
    let place = Transform::from_matrix(place.to_matrix());
    // Crops sown in this frame, not yet in the queries.
    let mut sown: Vec<(Vec2, CropKind)> = vec![];
    for action in actions.read() {
        match *action {
            GardenAction::Dig { at, from } => {
                let from = from
                    .and_then(|from| garden.nearest(from, HOLE_SPACING, |_| true))
                    .map(|index| garden.holes[index].at);
                // Onto a hole already there: joined to it, if coming from another.
                let at = match garden.nearest(at, HOLE_SPACING * 0.75, |_| true) {
                    Some(index) => {
                        if from.is_none() {
                            continue;
                        }
                        garden.holes[index].at
                    }
                    None => {
                        if !garden.can_dig(&data, at) {
                            continue;
                        }
                        garden.beds.touch_around(at, HOLE_CLEARING);
                        let water = commands
                            .spawn((
                                Mesh3d(meshes.add(soil::hole_water(&data, at))),
                                MeshMaterial3d(soil.water()),
                                place,
                                Visibility::Hidden,
                                NotShadowCaster,
                            ))
                            .id();
                        garden.holes.push(Hole {
                            at,
                            moisture: 0.0,
                            irrigated: false,
                            crop: None,
                            clearing: HOLE_CLEARING,
                            water,
                            flood: 0.0,
                            standing: 0.0,
                        });
                        garden.clear_grass(&mut data, at);
                        events.write(GardenEvent::Dug(at));
                        at
                    }
                };
                // A furrow only to a hole near enough: a row, not a jump.
                let Some(from) =
                    from.filter(|from| from.distance(at) < ROW_STEP * 2.5 && *from != at)
                else {
                    continue;
                };
                if garden.joined(from, at) {
                    continue;
                }
                garden.beds.touch_line(from, at);
                let water = commands
                    .spawn((
                        Mesh3d(meshes.add(soil::furrow_water(&data, from, at))),
                        MeshMaterial3d(soil.water()),
                        place,
                        Visibility::Hidden,
                        NotShadowCaster,
                    ))
                    .id();
                garden.furrows.push(Furrow {
                    ends: [from, at],
                    water,
                    fill: 0.0,
                    filling: None,
                    from_first: true,
                    standing: 0.0,
                });
                garden.changed = true;
            }
            GardenAction::Sow { at, kind, growth } => {
                let Some(index) = garden.nearest(at, REACH, |hole| hole.crop.is_none()) else {
                    continue;
                };
                let hole_at = garden.holes[index].at;
                let crowded = sown.iter().any(|(p, other)| {
                    p.distance(hole_at) < kind.spacing().max(other.spacing()) - 0.02
                });
                if crowded || !garden.can_sow(index, kind, &crops) {
                    continue;
                }
                sown.push((hole_at, kind));
                *planted += 1;
                let local = Vec3::new(hole_at.x, data.height_at(hole_at) - 0.02, hole_at.y);
                let seed = ((hole_at.x * 1000.0) as i32 as u32)
                    ^ ((hole_at.y * 1000.0) as i32 as u32).rotate_left(16)
                    ^ planted.wrapping_mul(2_654_435_761);
                let crop = commands
                    .spawn((
                        Crop {
                            kind,
                            growth: growth.clamp(0.0, 1.0),
                            seed,
                        },
                        Transform::from_translation(place.transform_point(local)),
                        Visibility::default(),
                    ))
                    .id();
                garden.holes[index].crop = Some(crop);
                garden.holes[index].clearing = CROP_CLEARING;
                garden.beds.touch_around(hole_at, CROP_CLEARING);
                garden.clear_grass(&mut data, hole_at);
                events.write(GardenEvent::Sown {
                    at: hole_at,
                    kind,
                    crop,
                });
            }
            GardenAction::Water(at) => {
                let mut wetted = vec![];
                for (index, hole) in garden.holes.iter_mut().enumerate() {
                    if hole.at.distance(at) <= WATERING {
                        hole.moisture = 1.0;
                        hole.standing = water::STANDING;
                        wetted.push(index);
                    }
                }
                events.write(GardenEvent::Watered(at));
                // On along the furrows, to the holes not above the water.
                let starts: Vec<(usize, f32)> = wetted
                    .iter()
                    .map(|&index| {
                        let level = data.height_at(garden.holes[index].at) + water::POURED_HEAD;
                        (index, level)
                    })
                    .collect();
                water::pour(&mut garden, &data, &starts, time.elapsed_secs());
            }
            GardenAction::Harvest(at) => {
                let ripe = |hole: &Hole| {
                    hole.crop
                        .and_then(|crop| crops.get(crop).ok())
                        .is_some_and(|crop| crop.growth >= 1.0)
                };
                let Some(index) = garden.nearest(at, REACH, ripe) else {
                    continue;
                };
                let Some(crop) = garden.holes[index].crop else {
                    continue;
                };
                let Ok(mut grown) = crops.get_mut(crop) else {
                    continue;
                };
                let count = grown.kind.yield_count();
                *harvest.0.entry(grown.kind).or_default() += count;
                events.write(GardenEvent::Harvested {
                    at: garden.holes[index].at,
                    kind: grown.kind,
                    count,
                });
                match grown.kind.regrows_from() {
                    Some(back) => grown.growth = back,
                    None => {
                        commands.entity(crop).despawn();
                        garden.holes[index].crop = None;
                    }
                }
            }
            GardenAction::Clear(at) => {
                if let Some(index) = garden.nearest(at, REACH, |hole| hole.crop.is_some()) {
                    if let Some(crop) = garden.holes[index].crop.take() {
                        let kind = crops.get(crop).map(|crop| crop.kind).ok();
                        commands.entity(crop).despawn();
                        if let Some(kind) = kind {
                            events.write(GardenEvent::Pulled {
                                at: garden.holes[index].at,
                                kind,
                            });
                        }
                    }
                    continue;
                }
                let Some(index) = garden.nearest(at, REACH, |_| true) else {
                    continue;
                };
                let hole = garden.holes.swap_remove(index);
                commands.entity(hole.water).despawn();
                garden.beds.touch_around(hole.at, hole.clearing);
                garden.clear_grass(&mut data, hole.at);
                // Its furrows go with it.
                let Garden { furrows, beds, .. } = &mut *garden;
                furrows.retain(|furrow| {
                    let touches = furrow.ends.iter().any(|end| end.distance(hole.at) < 0.001);
                    if touches {
                        commands.entity(furrow.water).despawn();
                        beds.touch_line(furrow.ends[0], furrow.ends[1]);
                    }
                    !touches
                });
                garden.changed = true;
                events.write(GardenEvent::Filled(hole.at));
            }
            GardenAction::Source { at, head } => {
                let entity = commands
                    .spawn((
                        Mesh3d(meshes.add(soil::basin_mesh(at))),
                        MeshMaterial3d(soil.stone()),
                        place.mul_transform(Transform::from_translation(Vec3::new(
                            at.x,
                            data.height_at(at),
                            at.y,
                        ))),
                    ))
                    .with_child((
                        Mesh3d(meshes.add(soil::basin_water())),
                        MeshMaterial3d(soil.water()),
                        NotShadowCaster,
                    ))
                    .id();
                garden.sources.push(Source { at, head, entity });
                garden.changed = true;
            }
            GardenAction::Sleep => {
                new_day(&mut garden, &mut clock, &mut crops, &mut events);
            }
        }
    }
}

/// The hours go by; at dawn, a new day.
fn pass_time(
    time: Res<Time>,
    settings: Res<GardenSettings>,
    mut clock: ResMut<GardenClock>,
    mut garden: ResMut<Garden>,
    mut crops: Query<&mut Crop>,
    mut events: MessageWriter<GardenEvent>,
) {
    let Some(length) = settings.day_length else {
        return;
    };
    let hours = time.delta_secs() * settings.speed / length.max(1.0) * 24.0;
    clock.since_dawn += hours;
    // The earth dries as the day goes, but stays watered until dawn.
    for hole in &mut garden.holes {
        if hole.irrigated {
            hole.moisture = 1.0;
        } else if hole.moisture > 0.0 {
            hole.moisture = (hole.moisture - hours / 24.0 * 0.8).max(0.15);
        }
    }
    if clock.since_dawn >= 24.0 {
        new_day(&mut garden, &mut clock, &mut crops, &mut events);
    }
}

/// Dawn: what was watered the day before grows; the earth is dry again, but where it is
/// irrigated.
pub(crate) fn new_day(
    garden: &mut Garden,
    clock: &mut GardenClock,
    crops: &mut Query<&mut Crop>,
    events: &mut MessageWriter<GardenEvent>,
) {
    clock.day += 1;
    clock.since_dawn = 0.0;
    events.write(GardenEvent::NewDay(clock.day));
    for hole in &mut garden.holes {
        let watered = hole.moisture > 0.0 || hole.irrigated;
        hole.moisture = if hole.irrigated { 1.0 } else { 0.0 };
        let Some(entity) = hole.crop else { continue };
        let Ok(mut crop) = crops.get_mut(entity) else {
            continue;
        };
        if !watered || crop.growth >= 1.0 {
            continue;
        }
        crop.growth += 1.0 / crop.kind.days() as f32;
        if crop.growth > 0.999 {
            crop.growth = 1.0;
        }
        events.write(GardenEvent::Grew {
            at: hole.at,
            kind: crop.kind,
            crop: entity,
            ripe: crop.growth >= 1.0,
        });
    }
}
