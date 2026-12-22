//! Water along the furrows.
//!
//! It runs from a hole to the next along their furrow if that one is not above its level:
//! poured from the can, a little above the hole it falls in, and not far; from a source, up
//! to its level, as far as the furrows go. It runs at walking pace, and is seen running.

use bevy::prelude::*;
use bevy_anime_terrain::prelude::*;

use crate::{Garden, GardenEvent, GardenSettings, POURED_REACH, SOURCE_REACH};

/// How fast the water runs along a furrow, in metres a second.
pub(crate) const FLOW_SPEED: f32 = 0.9;
/// Seconds poured water stands in a hole or a furrow before it has soaked in.
pub(crate) const STANDING: f32 = 5.0;
/// How far water sinks as it soaks in: below the bottom, out of sight.
const SINK: f32 = 0.022;
/// Poured water rises this much above the hole it falls in.
pub(crate) const POURED_HEAD: f32 = 0.04;
/// A hole a little above the water still gets it: the ground is not that even.
const LEVEL_SLACK: f32 = 0.02;

/// The water on its way to a hole: there at `when`, in seconds of [`Time::elapsed_secs`].
#[derive(Clone, Debug)]
pub(crate) struct Wave {
    at: Vec2,
    when: f32,
    /// From a source: the hole stays wet.
    irrigates: bool,
}

/// The water running along a furrow, from `start` to `end`.
#[derive(Clone, Copy, Debug)]
pub(crate) struct Filling {
    start: f32,
    end: f32,
}

/// For each hole, the furrows from it, and the hole at their other end.
fn links(garden: &Garden) -> Vec<Vec<(usize, usize)>> {
    let mut links = vec![vec![]; garden.holes.len()];
    for (index, furrow) in garden.furrows.iter().enumerate() {
        let (Some(a), Some(b)) = (
            garden.hole_at(furrow.ends[0]),
            garden.hole_at(furrow.ends[1]),
        ) else {
            continue;
        };
        links[a].push((index, b));
        links[b].push((index, a));
    }
    links
}

/// How the water runs from some holes, each with its level: how far it goes to each hole it
/// reaches, and from which hole, along which furrow.
struct Run {
    distance: Vec<f32>,
    via: Vec<Option<(usize, usize)>>,
}

fn run(garden: &Garden, data: &TerrainData, starts: &[(usize, f32)], reach: f32) -> Run {
    let count = garden.holes.len();
    let links = links(garden);
    let mut distance = vec![f32::INFINITY; count];
    let mut level = vec![f32::NEG_INFINITY; count];
    let mut via = vec![None; count];
    let mut done = vec![false; count];
    for &(index, start_level) in starts {
        distance[index] = 0.0;
        level[index] = level[index].max(start_level);
    }
    // The nearest hole not yet done, each time: there are not many.
    while let Some(here) = (0..count)
        .filter(|&i| !done[i] && distance[i].is_finite())
        .min_by(|&a, &b| distance[a].total_cmp(&distance[b]))
    {
        done[here] = true;
        for &(furrow, next) in &links[here] {
            if done[next] || data.height_at(garden.holes[next].at) > level[here] + LEVEL_SLACK {
                continue;
            }
            let far = distance[here] + garden.furrows[furrow].length();
            if far > reach || far >= distance[next] {
                continue;
            }
            distance[next] = far;
            level[next] = level[here];
            via[next] = Some((here, furrow));
        }
    }
    Run { distance, via }
}

/// Sends the water of a run on its way: along each furrow it takes, to each hole it
/// reaches; but where it already is.
fn send(garden: &mut Garden, run: &Run, now: f32, irrigates: bool) {
    for (index, &far) in run.distance.iter().enumerate() {
        if !far.is_finite() {
            continue;
        }
        let hole = &garden.holes[index];
        let there = if irrigates {
            hole.irrigated
        } else {
            hole.flood > 0.9 && !hole.irrigated
        };
        if far > 0.0 && !there {
            garden.waves.push(Wave {
                at: hole.at,
                when: now + far / FLOW_SPEED,
                irrigates,
            });
        } else if far == 0.0 && irrigates && !there {
            garden.waves.push(Wave {
                at: hole.at,
                when: now,
                irrigates,
            });
        }
        let Some((from, furrow)) = run.via[index] else {
            continue;
        };
        let from_at = garden.holes[from].at;
        let furrow = &mut garden.furrows[furrow];
        if furrow.filling.is_some() || (furrow.fill > 0.9 && !irrigates) {
            continue;
        }
        if irrigates && furrow.fill > 0.99 {
            continue;
        }
        furrow.from_first = furrow.ends[0].distance(from_at) < 0.001;
        furrow.filling = Some(Filling {
            start: now + run.distance[from] / FLOW_SPEED,
            end: now + far / FLOW_SPEED,
        });
    }
}

/// Water poured in some holes, each with its level: on along their furrows.
pub(crate) fn pour(garden: &mut Garden, data: &TerrainData, starts: &[(usize, f32)], now: f32) {
    if starts.is_empty() {
        return;
    }
    let run = run(garden, data, starts, POURED_REACH);
    send(garden, &run, now, false);
}

/// The level of the water that feeds a hole, if any does: a source near it, or the water of
/// the terrain.
fn fed(garden: &Garden, data: &TerrainData, at: Vec2, terrain_water: bool) -> Option<f32> {
    let mut level = garden
        .sources
        .iter()
        .filter(|source| source.at.distance(at) <= SOURCE_REACH)
        .map(|source| data.height_at(source.at) + source.head)
        .reduce(f32::max);
    if terrain_water {
        for ring in [0.2, 0.35, SOURCE_REACH] {
            for side in 0..12 {
                let a = side as f32 / 12.0 * std::f32::consts::TAU;
                let p = at + Vec2::from_angle(a) * ring;
                if data.is_water(p) {
                    // Where it is water, the height is its surface.
                    let surface = data.height_at(p);
                    level = Some(level.map_or(surface, |l: f32| l.max(surface)));
                }
            }
        }
    }
    let level = level?;
    (data.height_at(at) <= level + LEVEL_SLACK).then_some(level)
}

/// When the furrows or the sources change: which holes the sources feed, and the water sent
/// to those it newly reaches.
pub(crate) fn irrigate(
    mut garden: ResMut<Garden>,
    settings: Res<GardenSettings>,
    terrains: Query<&TerrainData>,
    time: Res<Time>,
) {
    if !garden.changed && !settings.is_changed() {
        return;
    }
    let Some(data) = garden.terrain().and_then(|t| terrains.get(t).ok()) else {
        return;
    };
    garden.changed = false;
    let starts: Vec<(usize, f32)> = garden
        .holes
        .iter()
        .enumerate()
        .filter_map(|(index, hole)| {
            fed(&garden, data, hole.at, settings.terrain_water).map(|level| (index, level))
        })
        .collect();
    let run = run(&garden, data, &starts, f32::INFINITY);
    // What no longer reaches a hole: it is cut off, though still wet today.
    garden.waves.retain(|wave| !wave.irrigates);
    for (index, hole) in garden.holes.iter_mut().enumerate() {
        if !run.distance[index].is_finite() {
            hole.irrigated = false;
        }
    }
    for furrow in &mut garden.furrows {
        if furrow.filling.is_some() && furrow.fill < 0.99 {
            furrow.filling = None;
        }
    }
    send(&mut garden, &run, time.elapsed_secs(), true);
}

/// The water reaches the holes it was sent to.
pub(crate) fn arrive(
    mut garden: ResMut<Garden>,
    time: Res<Time>,
    mut events: MessageWriter<GardenEvent>,
) {
    let now = time.elapsed_secs();
    if garden.waves.iter().all(|wave| wave.when > now) {
        return;
    }
    let waves = std::mem::take(&mut garden.waves);
    for wave in waves {
        if wave.when > now {
            garden.waves.push(wave);
            continue;
        }
        let Some(index) = garden.hole_at(wave.at) else {
            continue;
        };
        let hole = &mut garden.holes[index];
        hole.moisture = 1.0;
        hole.standing = STANDING;
        if wave.irrigates {
            hole.irrigated = true;
        }
        events.write(GardenEvent::Flowed(wave.at));
    }
}

/// The water in the holes and the furrows: it rises where it comes, runs along the furrows,
/// and soaks in once poured; where a source feeds it, it stays.
pub(crate) fn show(
    mut garden: ResMut<Garden>,
    terrains: Query<(&TerrainData, &GlobalTransform)>,
    mut shown: Query<(&mut Transform, &mut Visibility)>,
    time: Res<Time>,
) {
    let Some((data, place)) = garden.terrain().and_then(|t| terrains.get(t).ok()) else {
        return;
    };
    let place = place.to_matrix();
    let now = time.elapsed_secs();
    let dt = time.delta_secs();
    let Garden { holes, furrows, .. } = &mut *garden;

    for hole in holes.iter_mut() {
        hole.standing = (hole.standing - dt).max(0.0);
        let target = if hole.irrigated || hole.standing > 0.0 {
            1.0
        } else {
            0.0
        };
        // It rises fast, and soaks in slowly.
        let rate = if target > hole.flood { 5.0 } else { 0.5 };
        hole.flood += (target - hole.flood).clamp(-rate * dt, rate * dt);
        let Ok((mut transform, mut visibility)) = shown.get_mut(hole.water) else {
            continue;
        };
        set_visible(&mut visibility, hole.flood > 0.01);
        let local = Vec3::new(hole.at.x, data.height_at(hole.at), hole.at.y);
        // Coming: it spreads; soaking in, it sinks into the earth, under the banks first.
        let spread = if target > 0.0 { hole.flood } else { 1.0 };
        let scale = Vec3::new(spread, 1.0, spread);
        let sink = Vec3::Y * -SINK * (1.0 - hole.flood) * (1.0 - target);
        *transform = Transform::from_matrix(
            place * Mat4::from_scale_rotation_translation(scale, Quat::IDENTITY, local + sink),
        );
    }

    for furrow in furrows.iter_mut() {
        let both_fed = furrow.ends.iter().all(|end| {
            holes
                .iter()
                .find(|hole| hole.at.distance(*end) < 0.001)
                .is_some_and(|hole| hole.irrigated)
        });
        if let Some(filling) = furrow.filling {
            if now >= filling.end {
                furrow.fill = 1.0;
                furrow.filling = None;
                furrow.standing = STANDING;
            } else if now >= filling.start {
                let t = (now - filling.start) / (filling.end - filling.start).max(0.01);
                furrow.fill = furrow.fill.max(t);
            }
        } else if both_fed {
            furrow.fill = (furrow.fill + dt * 2.0).min(1.0);
        } else {
            furrow.standing = (furrow.standing - dt).max(0.0);
            if furrow.standing <= 0.0 {
                furrow.fill = (furrow.fill - dt * 0.5).max(0.0);
            }
        }
        let Ok((mut transform, mut visibility)) = shown.get_mut(furrow.water) else {
            continue;
        };
        set_visible(&mut visibility, furrow.fill > 0.01);
        // The strip lies along +X about the middle of the furrow: drawn from the end the
        // water came from, as far as it has run.
        let [a, b] = furrow.ends;
        let middle = (a + b) * 0.5;
        let along = (b - a).normalize_or(Vec2::X);
        let half = a.distance(b) * 0.5;
        let towards = if furrow.from_first { 1.0 } else { -1.0 };
        let draining = furrow.filling.is_none() && !both_fed && furrow.standing <= 0.0;
        // Running, it goes as far as it has come; soaking in, it sinks where it is.
        let run = if draining { 1.0 } else { furrow.fill };
        let shift = along * -towards * half * (1.0 - run);
        let center = middle + shift;
        let sink = if draining {
            -SINK * (1.0 - furrow.fill)
        } else {
            0.0
        };
        let local = Vec3::new(center.x, data.height_at(middle) + sink, center.y);
        let rotation = Quat::from_rotation_y((-along.y).atan2(along.x));
        *transform = Transform::from_matrix(
            place
                * Mat4::from_scale_rotation_translation(
                    Vec3::new(run.max(0.001), 1.0, 1.0),
                    rotation,
                    local,
                ),
        );
    }
}

fn set_visible(visibility: &mut Visibility, on: bool) {
    let wanted = if on {
        Visibility::Inherited
    } else {
        Visibility::Hidden
    };
    if *visibility != wanted {
        *visibility = wanted;
    }
}
