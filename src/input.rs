//! Gardening with the mouse, from a camera with [`GardenCursor`].
//!
//! - `1` trowel: a click digs a hole; held down, the hand draws a row of holes joined by a
//!   furrow, in any direction; from a hole already there, or onto one, the row joins it;
//! - `2` seeds (`2` again or the wheel: the next kind): in the hole under the mouse, or all
//!   along a row, held down;
//! - `3` watering can, `4` hands, to harvest: likewise;
//! - right click: pull the plant out, or fill the hole in;
//! - `J`: to bed, it is the next morning;
//! - `T`: time goes twenty times faster, or back.

use std::f32::consts::TAU;

use bevy::{input::mouse::MouseWheel, prelude::*};
use bevy_anime_terrain::prelude::*;

use crate::{
    Crop, CropKind, Garden, GardenAction, GardenClock, GardenSettings, HOLE_SPACING, Harvest,
    REACH, ROW_STEP, Stage, WATERING,
};

pub(crate) struct GardenInputPlugin;

impl Plugin for GardenInputPlugin {
    fn build(&self, app: &mut App) {
        app.init_resource::<Tool>()
            .init_resource::<Pointed>()
            .add_systems(
                Update,
                (choose, point, use_tool, draw_cursor, show_panel)
                    .chain()
                    .before(crate::act),
            );
    }
}

/// On a camera: the mouse gardens through it.
#[derive(Component, Default)]
pub struct GardenCursor;

#[derive(Resource, Clone, Copy, Debug, PartialEq, Eq, Default)]
pub enum Tool {
    #[default]
    Trowel,
    Seeds(CropKind),
    WateringCan,
    Hands,
}

/// The point of the terrain under the mouse, local to it; and where the hand last dug in
/// the row it draws.
#[derive(Resource, Default)]
struct Pointed {
    at: Option<Vec2>,
    row: Option<Vec2>,
}

fn choose(
    keys: Res<ButtonInput<KeyCode>>,
    mut wheel: MessageReader<MouseWheel>,
    mut tool: ResMut<Tool>,
    mut settings: ResMut<GardenSettings>,
    mut actions: MessageWriter<GardenAction>,
    cursors: Query<(), With<GardenCursor>>,
) {
    let scrolled: f32 = wheel.read().map(|w| w.y).sum();
    if cursors.is_empty() {
        return;
    }
    let next = |kind: CropKind, step: i32| {
        let all = CropKind::ALL;
        let at = all.iter().position(|k| *k == kind).unwrap_or(0) as i32;
        all[(at + step).rem_euclid(all.len() as i32) as usize]
    };
    if keys.just_pressed(KeyCode::Digit1) {
        *tool = Tool::Trowel;
    }
    if keys.just_pressed(KeyCode::Digit2) {
        *tool = match *tool {
            Tool::Seeds(kind) => Tool::Seeds(next(kind, 1)),
            _ => Tool::Seeds(CropKind::Carrot),
        };
    }
    if keys.just_pressed(KeyCode::Digit3) {
        *tool = Tool::WateringCan;
    }
    if keys.just_pressed(KeyCode::Digit4) {
        *tool = Tool::Hands;
    }
    if let Tool::Seeds(kind) = *tool
        && scrolled != 0.0
    {
        *tool = Tool::Seeds(next(kind, -scrolled.signum() as i32));
    }
    if keys.just_pressed(KeyCode::KeyJ) {
        actions.write(GardenAction::Sleep);
    }
    if keys.just_pressed(KeyCode::KeyT) {
        settings.speed = if settings.speed > 1.0 { 1.0 } else { 20.0 };
    }
}

fn point(
    mut pointed: ResMut<Pointed>,
    windows: Query<&Window>,
    cameras: Query<(&Camera, &GlobalTransform), With<GardenCursor>>,
    garden: Res<Garden>,
    terrains: Query<(&TerrainData, &GlobalTransform)>,
) {
    pointed.at = None;
    let Some((camera, eye)) = cameras.iter().next() else {
        return;
    };
    let Some(cursor) = windows.iter().find_map(|w| w.cursor_position()) else {
        return;
    };
    let Some((data, place)) = garden.terrain().and_then(|t| terrains.get(t).ok()) else {
        return;
    };
    let Ok(ray) = camera.viewport_to_world(eye, cursor) else {
        return;
    };
    let to_local = place.affine().inverse();
    let origin = to_local.transform_point3(ray.origin);
    let Ok(direction) = Dir3::new(to_local.transform_vector3(*ray.direction)) else {
        return;
    };
    pointed.at = data
        .raycast(Ray3d::new(origin, direction), 600.0)
        .map(|hit| hit.xz());
}

fn use_tool(
    mouse: Res<ButtonInput<MouseButton>>,
    mut pointed: ResMut<Pointed>,
    tool: Res<Tool>,
    garden: Res<Garden>,
    mut actions: MessageWriter<GardenAction>,
    mut last: Local<Option<Vec2>>,
) {
    let Some(at) = pointed.at else {
        return;
    };
    if mouse.just_pressed(MouseButton::Right) {
        actions.write(GardenAction::Clear(at));
    }
    if !mouse.pressed(MouseButton::Left) {
        *last = None;
        pointed.row = None;
        return;
    }
    if *tool == Tool::Trowel {
        // A hole where the hand comes down, then one every step along the way it goes.
        let Some(mut from) = pointed.row else {
            // From a hole already there, the row goes on from it.
            match garden.nearest(at, REACH, |_| true) {
                Some(index) => pointed.row = Some(garden.holes[index].at),
                None => {
                    actions.write(GardenAction::Dig { at, from: None });
                    pointed.row = Some(at);
                }
            }
            return;
        };
        while from.distance(at) >= ROW_STEP {
            let next = from + (at - from).normalize() * ROW_STEP;
            actions.write(GardenAction::Dig {
                at: next,
                from: Some(from),
            });
            from = next;
        }
        pointed.row = Some(from);
        return;
    }
    // The others, once on pressing, then every few centimetres along the way.
    if last.is_some_and(|last| last.distance(at) < 0.08) {
        return;
    }
    *last = Some(at);
    actions.write(match *tool {
        Tool::Trowel => unreachable!(),
        Tool::Seeds(kind) => GardenAction::Sow {
            at,
            kind,
            growth: 0.0,
        },
        Tool::WateringCan => GardenAction::Water(at),
        Tool::Hands => GardenAction::Harvest(at),
    });
}

/// A ring on the ground under the mouse, white where the tool can do something, red where
/// it cannot; and around the hole it would act on.
fn draw_cursor(
    mut gizmos: Gizmos,
    pointed: Res<Pointed>,
    tool: Res<Tool>,
    garden: Res<Garden>,
    terrains: Query<(&TerrainData, &GlobalTransform)>,
    crops: Query<&mut Crop>,
) {
    let Some(at) = pointed.at else {
        return;
    };
    let Some((data, place)) = garden.terrain().and_then(|t| terrains.get(t).ok()) else {
        return;
    };
    let ripe = |crop: Option<Entity>| {
        crop.and_then(|crop| crops.get(crop).ok())
            .is_some_and(|crop| crop.stage() == Stage::Ripe)
    };
    let (useful, target, radius) = match *tool {
        Tool::Trowel => match pointed.row {
            // On a hole: a row can start from it.
            None if garden.nearest(at, REACH, |_| true).is_some() => {
                (true, garden.nearest(at, REACH, |_| true), 0.2)
            }
            row => {
                let from = row.unwrap_or(at);
                let next = if from.distance(at) >= ROW_STEP {
                    from + (at - from).normalize() * ROW_STEP
                } else {
                    at
                };
                let onto = row.is_some() && garden.nearest(next, HOLE_SPACING, |_| true).is_some();
                (garden.can_dig(data, next) || onto, None, 0.15)
            }
        },
        Tool::Seeds(kind) => {
            let hole = garden.nearest(at, REACH, |hole| hole.crop.is_none());
            let room = hole.is_some_and(|index| garden.can_sow(index, kind, &crops));
            (room, hole, kind.spacing() * 0.5)
        }
        Tool::WateringCan => (
            garden.nearest(at, WATERING, |_| true).is_some(),
            None,
            WATERING,
        ),
        Tool::Hands => {
            let hole = garden.nearest(at, REACH, |hole| ripe(hole.crop));
            (hole.is_some(), hole, 0.12)
        }
    };
    let color = if useful {
        Color::srgba(1.0, 0.97, 0.85, 0.9)
    } else {
        Color::srgba(0.95, 0.35, 0.3, 0.7)
    };
    let center = target.map_or(at, |index| garden.holes[index].at);
    let ring = |center: Vec2, radius: f32| -> Vec<Vec3> {
        (0..=24)
            .map(|i| {
                let a = i as f32 / 24.0 * TAU;
                let p = center + Vec2::new(a.cos(), a.sin()) * radius;
                place.transform_point(Vec3::new(p.x, data.height_at(p) + 0.08, p.y))
            })
            .collect()
    };
    gizmos.linestrip(ring(center, radius), color);
    // The row being drawn: from the last hole to the hand.
    if let (Tool::Trowel, Some(from)) = (*tool, pointed.row) {
        let line: Vec<Vec3> = (0..=8)
            .map(|i| {
                let p = from.lerp(at, i as f32 / 8.0);
                place.transform_point(Vec3::new(p.x, data.height_at(p) + 0.08, p.y))
            })
            .collect();
        gizmos.linestrip(line, color.with_alpha(0.5));
    }
}

#[derive(Component)]
struct Panel;

/// The tool in hand, what the hole under the mouse needs, and what has been picked.
#[allow(clippy::too_many_arguments)]
fn show_panel(
    mut commands: Commands,
    mut panel: Query<&mut Text, With<Panel>>,
    cursors: Query<(), With<GardenCursor>>,
    tool: Res<Tool>,
    settings: Res<GardenSettings>,
    clock: Res<GardenClock>,
    harvest: Res<Harvest>,
    pointed: Res<Pointed>,
    garden: Res<Garden>,
    crops: Query<&mut Crop>,
) {
    let Ok(mut text) = panel.single_mut() else {
        commands.spawn((
            Panel,
            Text::new(""),
            TextFont {
                font_size: bevy::text::FontSize::Px(18.0),
                font: bevy::text::FontSource::Families(
                    "Segoe UI, Noto Sans, DejaVu Sans, sans-serif".into(),
                ),
                ..default()
            },
            TextColor(Color::srgb(1.0, 0.98, 0.92)),
            TextShadow {
                offset: Vec2::new(1.5, 1.5),
                color: Color::srgba(0.1, 0.15, 0.1, 0.7),
            },
            Node {
                position_type: PositionType::Absolute,
                left: Val::Px(20.0),
                bottom: Val::Px(18.0),
                ..default()
            },
        ));
        return;
    };
    if cursors.is_empty() {
        text.0.clear();
        return;
    }
    let mark = |on: bool| if on { "▶ " } else { "    " };
    let seeds = match *tool {
        Tool::Seeds(kind) => kind.name(),
        _ => "…",
    };
    let hour = clock.hour();
    let mut lines = vec![
        format!(
            "Jour {} — {:02}h{:02}",
            clock.day,
            hour as u32,
            (hour.fract() * 60.0) as u32
        ),
        String::new(),
        format!(
            "{}1 Pelle (maintenir : un sillon)",
            mark(*tool == Tool::Trowel)
        ),
        format!(
            "{}2 Graines : {seeds}",
            mark(matches!(*tool, Tool::Seeds(_)))
        ),
        format!("{}3 Arrosoir", mark(*tool == Tool::WateringCan)),
        format!("{}4 Mains (récolter)", mark(*tool == Tool::Hands)),
        "Clic droit : arracher / reboucher".into(),
        "J : dormir (jour suivant)".into(),
        format!(
            "T : temps ×{}",
            if settings.speed > 1.0 { "1" } else { "20" }
        ),
    ];
    let hole = pointed
        .at
        .and_then(|at| garden.nearest(at, REACH, |_| true))
        .map(|index| &garden.holes[index]);
    if let Some(hole) = hole {
        let water = if hole.irrigated {
            "irriguée"
        } else if hole.moisture > 0.0 {
            "arrosée"
        } else {
            "sèche, à arroser"
        };
        let growing =
            hole.crop
                .and_then(|crop| crops.get(crop).ok())
                .map(|crop| match crop.days_left() {
                    0 => format!("{} mûr(e) !", crop.kind.name()),
                    1 => format!("{}, mûr(e) demain", crop.kind.name()),
                    days => format!("{}, mûr(e) dans {days} jours", crop.kind.name()),
                });
        lines.push(String::new());
        lines.push(format!(
            "Terre {water}{}",
            growing.map(|g| format!(" — {g}")).unwrap_or_default()
        ));
    }
    let picked: Vec<String> = CropKind::ALL
        .iter()
        .filter_map(|kind| harvest.0.get(kind).map(|n| format!("{} {n}", kind.name())))
        .collect();
    if !picked.is_empty() {
        lines.push(String::new());
        lines.push(format!("Récolte : {}", picked.join(", ")));
    }
    let shown = lines.join("\n");
    if text.0 != shown {
        text.0 = shown;
    }
}
