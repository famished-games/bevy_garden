//! What the hands feel, seen: crumbs of earth fly from the trowel, drops fall from the can,
//! the plants spring when sown, watered, grown; what is picked jumps out, and its count
//! floats up; ripe plants twinkle; each morning says its day.

use std::f32::consts::{PI, TAU};

use bevy::{light::NotShadowCaster, prelude::*};
use bevy_anime_terrain::prelude::*;

use crate::{
    Crop, CropKind, Garden, GardenCursor, Stage, WATERING,
    crops::{Bounce, Looks},
    palette::Palette,
};

/// What happened in the garden, at points local to the terrain: for the game's sounds.
#[derive(Message, Clone, Copy, Debug)]
pub enum GardenEvent {
    /// A hole was dug.
    Dug(Vec2),
    Sown {
        at: Vec2,
        kind: CropKind,
        crop: Entity,
    },
    /// The can was poured.
    Watered(Vec2),
    /// Water running along a furrow reached a hole.
    Flowed(Vec2),
    /// At dawn: a plant grew a day.
    Grew {
        at: Vec2,
        kind: CropKind,
        crop: Entity,
        ripe: bool,
    },
    Harvested {
        at: Vec2,
        kind: CropKind,
        count: u32,
    },
    /// A plant was pulled out.
    Pulled { at: Vec2, kind: CropKind },
    /// A hole was filled in.
    Filled(Vec2),
    /// The day it now is.
    NewDay(u32),
}

/// The bits that fly.
#[derive(Resource)]
pub(crate) struct Bits {
    /// A pebble: a clod, a drop, a mote.
    round: Handle<Mesh>,
    leaf_shape: Handle<Mesh>,
    earth: Handle<StandardMaterial>,
    water: Handle<StandardMaterial>,
    leaf: Handle<StandardMaterial>,
    /// Light floating over what is ripe.
    mote: Handle<StandardMaterial>,
}

/// Once the colours of the terrain are known: the clods are of its earth, the leaves of its
/// greens.
pub(crate) fn make_bits(
    mut commands: Commands,
    bits: Option<Res<Bits>>,
    palette: Option<Res<Palette>>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
) {
    let Some(palette) = palette.filter(|_| bits.is_none()) else {
        return;
    };
    let mut flat = |c: Vec3| {
        materials.add(StandardMaterial {
            base_color: Color::linear_rgb(c.x, c.y, c.z),
            perceptual_roughness: 1.0,
            double_sided: true,
            cull_mode: None,
            ..default()
        })
    };
    let earth = flat(palette.turned * 1.05);
    let leaf = flat(palette.grass[0].lerp(palette.grass[1], 0.5));
    let shallow = palette.shallow.lerp(Vec3::ONE, 0.35);
    let water = materials.add(StandardMaterial {
        base_color: Color::linear_rgba(shallow.x, shallow.y, shallow.z, 0.85),
        alpha_mode: AlphaMode::Blend,
        perceptual_roughness: 0.1,
        ..default()
    });
    let mote = materials.add(StandardMaterial {
        base_color: Color::srgb(1.0, 0.93, 0.62),
        emissive: LinearRgba::rgb(2.6, 2.2, 1.1),
        unlit: true,
        ..default()
    });
    commands.insert_resource(Bits {
        round: meshes.add(Sphere::new(0.5).mesh().ico(1).unwrap()),
        leaf_shape: meshes.add(Ellipse::new(0.5, 0.25).mesh().resolution(8)),
        earth,
        water,
        leaf,
        mote,
    });
}

/// A bit flying, then gone.
#[derive(Component)]
pub(crate) struct Bit {
    velocity: Vec3,
    spin: Vec3,
    gravity: f32,
    age: f32,
    life: f32,
    size: Vec3,
}

/// A few words floating up from a point, or the day, at the top of the screen.
#[derive(Component)]
pub(crate) struct Floating {
    /// `None`: the day, at the top.
    from: Option<Vec3>,
    age: f32,
    life: f32,
    /// What was picked, how many: picked again nearby soon after, it counts up.
    picked: Option<(CropKind, u32)>,
}

/// Each bit its own way.
pub(crate) struct Dice(u32);

impl Dice {
    fn roll(&mut self) -> f32 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 17;
        self.0 ^= self.0 << 5;
        (self.0 >> 8) as f32 / (1u32 << 24) as f32
    }

    fn range(&mut self, low: f32, high: f32) -> f32 {
        low + (high - low) * self.roll()
    }

    /// Outwards, at some angle, at some speed.
    fn outwards(&mut self, speed: (f32, f32), up: (f32, f32)) -> Vec3 {
        let a = self.range(0.0, TAU);
        let s = self.range(speed.0, speed.1);
        Vec3::new(a.cos() * s, self.range(up.0, up.1), a.sin() * s)
    }

    fn spin(&mut self) -> Vec3 {
        Vec3::new(
            self.range(-9.0, 9.0),
            self.range(-9.0, 9.0),
            self.range(-9.0, 9.0),
        )
    }
}

#[allow(clippy::too_many_arguments)]
pub(crate) fn react(
    mut commands: Commands,
    mut events: MessageReader<GardenEvent>,
    garden: Res<Garden>,
    terrains: Query<(&TerrainData, &GlobalTransform)>,
    bits: Option<Res<Bits>>,
    looks: Option<Res<Looks>>,
    mut labels: Query<(Entity, &mut Floating, &Children)>,
    mut texts: Query<&mut Text>,
    mut dice: Local<Option<Dice>>,
) {
    let dice = dice.get_or_insert(Dice(0x9E37_79B9));
    let Some(bits) = bits else {
        events.clear();
        return;
    };
    let Some((data, place)) = garden.terrain().and_then(|t| terrains.get(t).ok()) else {
        events.clear();
        return;
    };
    let ground = |at: Vec2, lift: f32| {
        place.transform_point(Vec3::new(at.x, data.height_at(at) + lift, at.y))
    };
    let crumbs = |commands: &mut Commands, dice: &mut Dice, at: Vec2, count: u32| {
        for _ in 0..count {
            let size = dice.range(0.022, 0.045);
            let from = ground(at, 0.04) + dice.outwards((0.0, 0.06), (0.0, 0.0));
            let bit = Bit {
                velocity: dice.outwards((0.5, 1.4), (1.4, 2.6)),
                spin: dice.spin(),
                gravity: 9.8,
                age: 0.0,
                life: dice.range(0.4, 0.6),
                size: Vec3::splat(size),
            };
            fly(commands, &bits.round, &bits.earth, from, bit);
        }
    };
    let leaves = |commands: &mut Commands, dice: &mut Dice, from: Vec3, count: u32| {
        for _ in 0..count {
            let bit = Bit {
                velocity: dice.outwards((0.4, 1.0), (1.0, 2.0)),
                spin: dice.spin(),
                gravity: 4.0,
                age: 0.0,
                life: dice.range(0.5, 0.8),
                size: Vec3::splat(dice.range(0.04, 0.065)),
            };
            fly(commands, &bits.leaf_shape, &bits.leaf, from, bit);
        }
    };
    let spring = |commands: &mut Commands, crop: Entity, strength: f32, delay: f32| {
        if let Ok(mut entity) = commands.get_entity(crop) {
            entity.insert(Bounce::new(strength, delay));
        }
    };

    for event in events.read() {
        match *event {
            GardenEvent::Dug(at) => crumbs(&mut commands, dice, at, 10),
            GardenEvent::Filled(at) => crumbs(&mut commands, dice, at, 6),
            GardenEvent::Sown { at, crop, .. } => {
                spring(&mut commands, crop, 0.6, 0.0);
                crumbs(&mut commands, dice, at, 3);
            }
            GardenEvent::Watered(at) => {
                // Drops from the spout, all over where it waters.
                for _ in 0..18 {
                    let a = dice.range(0.0, TAU);
                    let r = WATERING * 0.75 * dice.roll().sqrt();
                    let p = at + Vec2::from_angle(a) * r;
                    let bit = Bit {
                        velocity: Vec3::new(0.0, -dice.range(1.0, 1.8), 0.0),
                        spin: Vec3::ZERO,
                        gravity: 9.8,
                        age: -dice.range(0.0, 0.15),
                        life: 0.3,
                        size: Vec3::new(0.014, 0.045, 0.014),
                    };
                    fly(
                        &mut commands,
                        &bits.round,
                        &bits.water,
                        ground(p, dice.range(0.45, 0.65)),
                        bit,
                    );
                }
                for hole in &garden.holes {
                    if hole.at.distance(at) <= WATERING
                        && let Some(crop) = hole.crop
                    {
                        let delay = dice.range(0.0, 0.2);
                        spring(&mut commands, crop, 0.12, delay);
                    }
                }
            }
            GardenEvent::Flowed(at) => {
                // A little splash as the water comes in.
                for _ in 0..4 {
                    let bit = Bit {
                        velocity: dice.outwards((0.2, 0.5), (0.8, 1.3)),
                        spin: Vec3::ZERO,
                        gravity: 9.8,
                        age: 0.0,
                        life: 0.25,
                        size: Vec3::splat(0.018),
                    };
                    fly(
                        &mut commands,
                        &bits.round,
                        &bits.water,
                        ground(at, 0.05),
                        bit,
                    );
                }
            }
            GardenEvent::Grew { crop, .. } => {
                // The garden wakes, here and there.
                let delay = dice.range(0.1, 0.9);
                spring(&mut commands, crop, 0.35, delay);
            }
            GardenEvent::Harvested { at, kind, count } => {
                let top = ground(at, kind.height(Stage::Ripe) * 0.45);
                for i in 0..count.min(4) {
                    let side = dice.outwards((0.3, 0.7), (0.0, 0.0));
                    let bit = Bit {
                        velocity: side + Vec3::Y * dice.range(2.8, 3.4),
                        spin: Vec3::new(dice.range(-4.0, 4.0), dice.range(-6.0, 6.0), 0.0),
                        gravity: 7.0,
                        age: -0.08 * i as f32,
                        life: 0.95,
                        size: Vec3::ONE,
                    };
                    if let Some(looks) = &looks
                        && let Some(produce) = looks.produce.get(&kind)
                    {
                        fly(&mut commands, produce, &looks.material, top, bit);
                    }
                }
                leaves(&mut commands, dice, top, 6);
                if let Some(crop) = garden
                    .nearest(at, 0.01, |hole| hole.crop.is_some())
                    .and_then(|index| garden.holes[index].crop)
                {
                    spring(&mut commands, crop, 0.3, 0.0);
                }
                let words = |count: u32| {
                    let name = if count > 1 {
                        plural(kind)
                    } else {
                        kind.name().into()
                    };
                    format!("+{count} {name}")
                };
                let from = top + Vec3::Y * 0.3;
                // The same, picked just before nearby: one more.
                let near = labels.iter_mut().find(|(_, label, _)| {
                    label.age < 0.7
                        && label.picked.is_some_and(|(k, _)| k == kind)
                        && label.from.is_some_and(|p| p.distance(from) < 1.2)
                });
                if let Some((_, mut label, children)) = near {
                    let total = label.picked.map_or(0, |(_, n)| n) + count;
                    label.picked = Some((kind, total));
                    label.age = label.age.min(0.2);
                    for child in children.iter() {
                        if let Ok(mut text) = texts.get_mut(child) {
                            text.0 = words(total);
                        }
                    }
                } else {
                    floating(&mut commands, Some(from), words(count), Some((kind, count)));
                }
            }
            GardenEvent::Pulled { at, kind } => {
                let middle = ground(at, kind.height(Stage::Ripe) * 0.3);
                leaves(&mut commands, dice, middle, 8);
                crumbs(&mut commands, dice, at, 6);
            }
            GardenEvent::NewDay(day) => {
                // After a short night, the day before is still written there.
                for (label, _, _) in labels.iter().filter(|(_, label, _)| label.from.is_none()) {
                    commands.entity(label).despawn();
                }
                floating(&mut commands, None, format!("Jour {day}"), None);
            }
        }
    }
}

fn plural(kind: CropKind) -> String {
    format!("{}s", kind.name())
}

fn floating(
    commands: &mut Commands,
    from: Option<Vec3>,
    words: String,
    picked: Option<(CropKind, u32)>,
) {
    let banner = from.is_none();
    commands
        .spawn((
            Floating {
                from,
                age: 0.0,
                life: if banner { 2.6 } else { 1.4 },
                picked,
            },
            Node {
                position_type: PositionType::Absolute,
                width: Val::Percent(if banner { 100.0 } else { 0.0 }),
                top: Val::Percent(if banner { 12.0 } else { 0.0 }),
                justify_content: JustifyContent::Center,
                overflow: Overflow::visible(),
                ..default()
            },
            Visibility::Hidden,
        ))
        .with_child((
            Text::new(words),
            TextFont {
                font_size: bevy::text::FontSize::Px(if banner { 44.0 } else { 24.0 }),
                font: bevy::text::FontSource::Families(
                    "Segoe UI, Noto Sans, DejaVu Sans, sans-serif".into(),
                ),
                ..default()
            },
            TextColor(Color::srgb(1.0, 0.97, 0.85)),
            TextShadow {
                offset: Vec2::new(2.0, 2.0),
                color: Color::srgba(0.12, 0.18, 0.1, 0.75),
            },
            Node {
                flex_shrink: 0.0,
                ..default()
            },
        ));
}

/// The bits fly, spin, fall, and shrink away.
pub(crate) fn fly_bits(
    mut commands: Commands,
    time: Res<Time>,
    mut bits: Query<(Entity, &mut Bit, &mut Transform)>,
) {
    let dt = time.delta_secs();
    for (entity, mut bit, mut transform) in &mut bits {
        bit.age += dt;
        if bit.age < 0.0 {
            continue;
        }
        if bit.age >= bit.life {
            commands.entity(entity).despawn();
            continue;
        }
        bit.velocity.y -= bit.gravity * dt;
        transform.translation += bit.velocity * dt;
        transform.rotation *= Quat::from_scaled_axis(bit.spin * dt);
        // Pops in, stays, then shrinks away over the last third.
        let t = bit.age / bit.life;
        let grow = (bit.age / 0.07).min(1.0);
        let pop = 1.0 + 0.25 * (grow * PI).sin();
        let fade = ((1.0 - t) / 0.35).min(1.0);
        transform.scale = bit.size * grow * pop * fade;
    }
}

/// Over what is ripe, motes of light rise slowly, and fade.
pub(crate) fn sparkle(
    mut commands: Commands,
    time: Res<Time>,
    bits: Option<Res<Bits>>,
    crops: Query<(&Crop, &Transform)>,
    mut dice: Local<Option<Dice>>,
) {
    let Some(bits) = bits else { return };
    let dice = dice.get_or_insert(Dice(0x2545_F491));
    let dt = time.delta_secs();
    for (crop, transform) in &crops {
        if crop.growth < 1.0 || dice.roll() > dt * 0.9 {
            continue;
        }
        let height = crop.kind.height(Stage::Ripe) * transform.scale.y;
        let around = dice.outwards((0.0, height.min(0.5) * 0.6), (0.0, 0.0));
        let from = transform.translation + around + Vec3::Y * height * dice.range(0.4, 1.0);
        let bit = Bit {
            velocity: Vec3::new(
                dice.range(-0.06, 0.06),
                dice.range(0.12, 0.22),
                dice.range(-0.06, 0.06),
            ),
            spin: Vec3::ZERO,
            gravity: -0.05,
            age: 0.0,
            life: dice.range(1.4, 2.2),
            size: Vec3::splat(dice.range(0.02, 0.032)),
        };
        fly(&mut commands, &bits.round, &bits.mote, from, bit);
    }
}

/// The words float up and fade.
pub(crate) fn float_labels(
    mut commands: Commands,
    time: Res<Time>,
    cameras: Query<(&Camera, &GlobalTransform), With<GardenCursor>>,
    mut labels: Query<(Entity, &mut Floating, &mut Node, &mut Visibility, &Children)>,
    mut colors: Query<(&mut TextColor, &mut TextShadow)>,
) {
    let camera = cameras.iter().next();
    for (entity, mut label, mut node, mut visibility, children) in &mut labels {
        label.age += time.delta_secs();
        let t = label.age / label.life;
        if t >= 1.0 {
            commands.entity(entity).despawn();
            continue;
        }
        let shown = match label.from {
            None => {
                node.top = Val::Percent(12.0 - 3.0 * t);
                true
            }
            Some(from) => {
                let rise = Vec3::Y * 0.5 * (1.0 - (1.0 - t).powi(2));
                match camera
                    .and_then(|(camera, eye)| camera.world_to_viewport(eye, from + rise).ok())
                {
                    Some(at) => {
                        node.left = Val::Px(at.x);
                        node.top = Val::Px(at.y);
                        true
                    }
                    None => false,
                }
            }
        };
        let wanted = if shown {
            Visibility::Inherited
        } else {
            Visibility::Hidden
        };
        if *visibility != wanted {
            *visibility = wanted;
        }
        // In quickly, out slowly.
        let alpha = (t / 0.1).min(1.0) * ((1.0 - t) / 0.4).min(1.0);
        for child in children.iter() {
            if let Ok((mut color, mut shadow)) = colors.get_mut(child) {
                color.0.set_alpha(alpha);
                shadow.color.set_alpha(alpha * 0.75);
            }
        }
    }
}

fn fly<M: Material>(
    commands: &mut Commands,
    mesh: &Handle<Mesh>,
    material: &Handle<M>,
    from: Vec3,
    bit: Bit,
) {
    commands.spawn((
        Mesh3d(mesh.clone()),
        MeshMaterial3d(material.clone()),
        Transform::from_translation(from).with_scale(Vec3::ZERO),
        NotShadowCaster,
        bit,
    ));
}
