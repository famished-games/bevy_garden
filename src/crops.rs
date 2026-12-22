//! What can be grown, and how it stands, grows and springs. How it looks is modelled in Blender:
//! see models.rs.

use std::f32::consts::{FRAC_PI_2, PI, TAU};

use bevy::{platform::collections::HashMap, prelude::*};
use bevy_anime_terrain::prelude::*;

use crate::{
    Crop, Garden,
    models::{Files, Library, Model},
    paint::{CropMaterial, CropPaint},
};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Reflect)]
pub enum CropKind {
    Carrot,
    Tomato,
    Pumpkin,
    Sunflower,
}

impl CropKind {
    pub const ALL: [CropKind; 4] = [Self::Carrot, Self::Tomato, Self::Pumpkin, Self::Sunflower];

    /// Watered days from seed to ripe: it grows each morning after one.
    pub fn days(self) -> u32 {
        match self {
            Self::Carrot => 3,
            Self::Sunflower => 4,
            Self::Tomato => 5,
            Self::Pumpkin => 7,
        }
    }

    /// About how tall it stands at a stage, in metres.
    pub fn height(self, stage: Stage) -> f32 {
        let heights = match self {
            Self::Carrot => [0.10, 0.20, 0.34, 0.42],
            Self::Tomato => [0.12, 0.40, 0.85, 1.15],
            Self::Pumpkin => [0.12, 0.25, 0.40, 0.58],
            Self::Sunflower => [0.15, 0.50, 1.20, 1.95],
        };
        heights[stage as usize]
    }

    /// Room it needs: no other plant closer, in metres.
    pub fn spacing(self) -> f32 {
        match self {
            Self::Carrot => 0.22,
            Self::Tomato => 0.5,
            Self::Pumpkin => 0.85,
            Self::Sunflower => 0.35,
        }
    }

    /// How many are picked at once.
    pub fn yield_count(self) -> u32 {
        match self {
            Self::Tomato => 3,
            _ => 1,
        }
    }

    /// Tomatoes keep their plant once picked and ripen again, two days later: from this
    /// growth.
    pub fn regrows_from(self) -> Option<f32> {
        match self {
            Self::Tomato => Some(0.6),
            _ => None,
        }
    }

    pub fn name(self) -> &'static str {
        match self {
            Self::Carrot => "Carotte",
            Self::Tomato => "Tomate",
            Self::Pumpkin => "Citrouille",
            Self::Sunflower => "Tournesol",
        }
    }

    /// The name of its model.
    pub(crate) fn file(self) -> &'static str {
        match self {
            Self::Carrot => "carrot",
            Self::Tomato => "tomato",
            Self::Pumpkin => "pumpkin",
            Self::Sunflower => "sunflower",
        }
    }

    /// How much the wind moves it: 1 for the grass.
    pub(crate) fn response(self) -> f32 {
        match self {
            Self::Carrot => 0.8,
            // Held by its stake.
            Self::Tomato => 0.06,
            Self::Pumpkin => 0.3,
            Self::Sunflower => 0.12,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Stage {
    Sprout,
    Young,
    Grown,
    Ripe,
}

impl Stage {
    pub const ALL: [Stage; 4] = [Self::Sprout, Self::Young, Self::Grown, Self::Ripe];

    pub fn of(growth: f32) -> Self {
        match growth {
            g if g >= 1.0 => Self::Ripe,
            g if g >= 0.6 => Self::Grown,
            g if g >= 0.25 => Self::Young,
            _ => Self::Sprout,
        }
    }

    /// Its name in the models.
    pub(crate) fn file(self) -> &'static str {
        match self {
            Self::Sprout => "sprout",
            Self::Young => "young",
            Self::Grown => "grown",
            Self::Ripe => "ripe",
        }
    }

    /// Where a stage begins and ends, in growth.
    pub(crate) fn span(self) -> (f32, f32) {
        match self {
            Self::Sprout => (0.0, 0.25),
            Self::Young => (0.25, 0.6),
            Self::Grown => (0.6, 1.0),
            Self::Ripe => (1.0, 1.0),
        }
    }
}

/// Plants of each kind and stage, in a few variants; and what is picked of each.
#[derive(Resource)]
pub(crate) struct Looks {
    meshes: HashMap<(CropKind, Stage), Vec<Handle<Mesh>>>,
    pub(crate) produce: HashMap<CropKind, Handle<Mesh>>,
    pub(crate) material: Handle<CropMaterial>,
}

/// Once the models are loaded, and their material made. The files are then let go.
pub(crate) fn make_looks(
    mut commands: Commands,
    paint: Option<Res<CropPaint>>,
    library: Library,
    mut meshes: ResMut<Assets<Mesh>>,
) {
    let Some(paint) = paint else { return };
    let read = CropKind::ALL
        .iter()
        .map(|&kind| Some((kind, library.read(kind, &meshes)?)))
        .collect::<Option<Vec<_>>>();
    // Still loading.
    let Some(read) = read else { return };
    commands.remove_resource::<Files>();
    let mut looks = Looks {
        meshes: HashMap::default(),
        produce: HashMap::default(),
        material: paint.0.clone(),
    };
    for (kind, model) in read {
        // The others are shown all the same.
        let Model { stages, produce } = match model {
            Ok(model) => model,
            Err(reason) => {
                error!("{}.glb: {reason}", kind.file());
                continue;
            }
        };
        for (stage, variants) in stages {
            let variants = variants.into_iter().map(|mesh| meshes.add(mesh)).collect();
            looks.meshes.insert((kind, stage), variants);
        }
        looks.produce.insert(kind, meshes.add(produce));
    }
    commands.insert_resource(looks);
}

/// The stage of a plant, as shown.
#[derive(Component)]
pub(crate) struct Shown(Stage);

/// Plants new, or grown.
type ToShow = Or<(Changed<Crop>, Without<Shown>)>;

/// Gives each plant the mesh of its stage.
pub(crate) fn show(
    mut commands: Commands,
    looks: Option<Res<Looks>>,
    crops: Query<(Entity, &Crop, Option<&Shown>), ToShow>,
) {
    let Some(looks) = looks else { return };
    for (entity, crop, shown) in &crops {
        let stage = crop.stage();
        if shown.is_none_or(|shown| shown.0 != stage) {
            let Some(variants) = looks.meshes.get(&(crop.kind, stage)) else {
                continue;
            };
            commands.entity(entity).insert((
                Shown(stage),
                Mesh3d(variants[crop.seed as usize % variants.len()].clone()),
                MeshMaterial3d(looks.material.clone()),
            ));
        }
    }
}

/// A plant springs: sown, grown, watered. It squashes and stretches, less and less.
#[derive(Component, Clone, Copy, Debug)]
pub(crate) struct Bounce {
    /// Seconds since it began; below 0, before.
    pub age: f32,
    pub strength: f32,
}

impl Bounce {
    pub(crate) fn new(strength: f32, delay: f32) -> Self {
        Self {
            age: -delay,
            strength,
        }
    }
}

/// Bigger as it grows within a stage; springing. The sunflowers turn to the sun. The wind is in
/// crop.wesl.
pub(crate) fn pose(
    mut commands: Commands,
    time: Res<Time>,
    garden: Res<Garden>,
    styles: Query<&AnimeTerrainStyle>,
    mut crops: Query<(Entity, &Crop, &mut Transform, Option<&mut Bounce>)>,
    mut facing: Local<Option<f32>>,
) {
    // The way to the sun, followed slowly, and kept through the night; where it went down, if
    // the game begins at night.
    if let Some(style) = garden.terrain().and_then(|entity| styles.get(entity).ok())
        && (style.sun.y > 0.0 || facing.is_none())
    {
        let wanted = style.sun.x.to_radians() - FRAC_PI_2;
        let from = facing.unwrap_or(wanted);
        let turn = (wanted - from + PI).rem_euclid(TAU) - PI;
        *facing = Some(from + turn * (time.delta_secs() * 0.5).min(1.0));
    }
    let to_sun = facing.unwrap_or(0.0);
    for (entity, crop, mut transform, bounce) in &mut crops {
        let mut lean = 0.0;
        let own = (crop.seed % 6283) as f32 * 0.001;
        let yaw = match crop.kind {
            // Not all quite the same way.
            CropKind::Sunflower => to_sun + 0.35 * own.sin(),
            _ => own,
        };
        let (from, to) = crop.stage().span();
        let within = if to > from {
            (crop.growth - from) / (to - from)
        } else {
            1.0
        };
        let mut scale = Vec3::splat(0.7 + 0.3 * within);
        if let Some(mut bounce) = bounce {
            bounce.age += time.delta_secs();
            if bounce.age > 1.2 {
                commands.entity(entity).remove::<Bounce>();
            } else if bounce.age > 0.0 {
                // Up first, then down: a spring that dies away.
                let spring =
                    (bounce.age * 17.0).sin() * (-bounce.age * 4.5).exp() * bounce.strength;
                scale *= Vec3::new(1.0 - spring * 0.5, 1.0 + spring, 1.0 - spring * 0.5);
                lean += spring * 0.25 * (own * 7.0).sin();
            }
        }
        transform.set_if_neq(Transform {
            translation: transform.translation,
            rotation: Quat::from_rotation_z(lean) * Quat::from_rotation_y(yaw),
            scale,
        });
    }
}
