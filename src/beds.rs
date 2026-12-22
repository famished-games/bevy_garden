//! The earth of the garden, as one soft surface: round hollows where holes are, joined by
//! their furrows into long troughs between two banks of turned earth, which fade into the
//! bare ground of the terrain at their edges. Darker where it is wet. Around them the earth is
//! worked too, flat, up to a wavering edge a little beyond the clearing (see clearing.rs).
//!
//! Drawn by tiles, each made again when what lies on it changes.

use bevy::{
    asset::RenderAssetUsages,
    mesh::{Indices, PrimitiveTopology, VertexAttributeValues},
    platform::collections::{HashMap, HashSet},
    prelude::*,
};
use bevy_anime_terrain::prelude::*;

use crate::{Garden, palette::Palette};

/// The side of a tile, in metres.
const TILE: f32 = 1.6;
/// Between two points of a tile.
const STEP: f32 = 0.025;
/// How far from a hole or a furrow its banks reach the ground.
pub(crate) const OUTER: f32 = 0.3;
/// The bottom of a hole or a furrow, above the ground: the ground is drawn coarser.
const BOTTOM: f32 = 0.012;
/// The top of the banks.
const BANK: f32 = 0.065;
/// The flat bottom, then where the banks are highest.
const INNER: f32 = 0.05;
const CREST: f32 = 0.13;

/// The edge of the banks, under the ground.
const EDGE: f32 = -0.012;

/// The worked earth around, above the ground, and how far beyond the clearing it goes: the
/// grass stops a little farther still.
const AROUND: f32 = 0.022;
const BEYOND: f32 = 0.08;
/// How much its edge wavers.
const WAVER: f32 = 0.1;

/// How many points of a tile the earth takes to go down to the water or to a road.
const SHORE: usize = 2;

/// Where the water stands in a hole or a furrow, above the ground: under the banks.
pub(crate) const WATER_LIFT: f32 = 0.027;

/// The tiles drawn, and those to draw again.
#[derive(Default)]
pub(crate) struct Beds {
    tiles: HashMap<IVec2, Entity>,
    dirty: HashSet<IVec2>,
    /// How wet each hole was drawn: 0 dry, 1 damp, 2 wet.
    drawn_wet: HashMap<[i32; 2], u8>,
}

impl Beds {
    /// What lies around a point changed: the tiles there are drawn again.
    pub(crate) fn touch(&mut self, at: Vec2) {
        self.touch_within(at, OUTER);
    }

    /// The same, for the earth worked around it, as far as its clearing.
    pub(crate) fn touch_around(&mut self, at: Vec2, clearing: f32) {
        self.touch_within(at, clearing + BEYOND + WAVER);
    }

    fn touch_within(&mut self, at: Vec2, reach: f32) {
        let reach = reach + STEP;
        let low = ((at - reach) / TILE).floor().as_ivec2();
        let high = ((at + reach) / TILE).floor().as_ivec2();
        for y in low.y..=high.y {
            for x in low.x..=high.x {
                self.dirty.insert(IVec2::new(x, y));
            }
        }
    }

    /// Along a furrow.
    pub(crate) fn touch_line(&mut self, a: Vec2, b: Vec2) {
        let steps = (a.distance(b) / (TILE * 0.5)).ceil().max(1.0) as u32;
        for i in 0..=steps {
            self.touch(a.lerp(b, i as f32 / steps as f32));
        }
    }
}

fn key(at: Vec2) -> [i32; 2] {
    [
        (at.x * 1000.0).round() as i32,
        (at.y * 1000.0).round() as i32,
    ]
}

fn wet_level(moisture: f32) -> u8 {
    match moisture {
        m if m > 0.5 => 2,
        m if m > 0.0 => 1,
        _ => 0,
    }
}

/// Where a hole gets wetter or drier, its earth is drawn again.
pub(crate) fn follow_wet(mut garden: ResMut<Garden>) {
    let Garden {
        holes,
        furrows,
        beds,
        ..
    } = &mut *garden;
    for hole in holes.iter() {
        let level = wet_level(hole.moisture);
        let drawn = beds.drawn_wet.insert(key(hole.at), level);
        if drawn != Some(level) {
            beds.touch(hole.at);
            // The furrows from it are as wet as their drier end.
            for furrow in furrows.iter() {
                if furrow.ends.iter().any(|end| end.distance(hole.at) < 0.001) {
                    beds.touch_line(furrow.ends[0], furrow.ends[1]);
                }
            }
        }
    }
    let kept: HashSet<[i32; 2]> = holes.iter().map(|hole| key(hole.at)).collect();
    beds.drawn_wet.retain(|k, _| kept.contains(k));
}

/// A hole (a point) or a furrow (a segment), and how wet it is.
struct Feature {
    a: Vec2,
    b: Vec2,
    wet: f32,
    /// How far the earth is worked around it.
    around: f32,
}

impl Feature {
    fn distance(&self, p: Vec2) -> f32 {
        let ab = self.b - self.a;
        let t = if ab.length_squared() > 0.0 {
            ((p - self.a).dot(ab) / ab.length_squared()).clamp(0.0, 1.0)
        } else {
            0.0
        };
        p.distance(self.a + ab * t)
    }
}

fn smooth(t: f32) -> f32 {
    let t = t.clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

/// The height of the earth above the ground, at a distance from the nearest hole or furrow.
fn profile(d: f32) -> f32 {
    if d < INNER {
        BOTTOM
    } else if d < CREST {
        BOTTOM + (BANK - BOTTOM) * smooth((d - INNER) / (CREST - INNER))
    } else {
        // Down to below the ground at the edge: the terrain draws the seam.
        EDGE + (BANK - EDGE) * (1.0 - smooth((d - CREST) / (OUTER - CREST)))
    }
}

/// The colour of the earth at a point: turned and brushed in the beds, deeper in the hollows,
/// lighter on the banks, fading into the terrain's dirt at the edge.
fn color(palette: &Palette, p: Vec2, d: f32, wet: f32, edge: f32) -> [f32; 4] {
    let brush = bevy_anime_terrain::noise(p * 7.0, 41).clamp(-1.0, 1.0);
    let grain = bevy_anime_terrain::noise(p * 38.0, 43);
    let dirt = palette.dirt[0].lerp(
        palette.dirt[1],
        0.5 + 0.5 * bevy_anime_terrain::noise(p * 2.0, 47).clamp(-1.0, 1.0),
    );
    // Deep in the hollow, lit on the crest of the banks.
    let shade = if d < CREST {
        0.72 + 0.4 * smooth((d - 0.02) / (CREST - 0.02))
    } else {
        1.12 - 0.12 * smooth((d - CREST) / (OUTER - CREST))
    };
    let mut earth = palette.turned * shade * (0.95 + 0.07 * brush);
    // Clods catch the light.
    if grain > 0.55 {
        earth *= 1.12;
    }
    // Wet: darker and a little cooler.
    let wetness = match wet {
        w if w > 0.5 => 1.0,
        w if w > 0.0 => 0.5,
        _ => 0.0,
    };
    earth *= Vec3::ONE.lerp(Vec3::new(0.66, 0.64, 0.7), wetness);
    let bed = 1.0 - smooth((d - 0.24) / (OUTER - 0.24));
    // Around: the same earth, drier, in broad strokes, with a few darker clods.
    let broad = bevy_anime_terrain::noise(p * Vec2::new(3.0, 9.0), 59).clamp(-1.0, 1.0);
    let mut around = palette.turned.lerp(dirt, 0.17 + 0.08 * broad) * (1.0 + 0.05 * brush);
    if grain > 0.6 {
        around *= 0.86;
    } else if grain < -0.62 {
        around *= 1.1;
    }
    let around = dirt.lerp(around, 0.75 + 0.25 * smooth(edge / 0.06));
    let c = around.lerp(earth, bed);
    [c.x, c.y, c.z, 1.0]
}

/// Draws again the tiles that changed.
pub(crate) fn build(
    mut commands: Commands,
    mut garden: ResMut<Garden>,
    palette: Option<Res<Palette>>,
    terrains: Query<(&TerrainData, &GlobalTransform)>,
    mut meshes: ResMut<Assets<Mesh>>,
    soil: Res<crate::soil::Soil>,
) {
    let Some(palette) = palette else { return };
    if garden.beds.dirty.is_empty() {
        return;
    }
    let Some((data, place)) = garden.terrain().and_then(|t| terrains.get(t).ok()) else {
        return;
    };
    let place = Transform::from_matrix(place.to_matrix());
    let moisture = |at: Vec2| {
        garden
            .hole_at(at)
            .map_or(0.0, |index| garden.holes[index].moisture)
    };
    let mut features: Vec<Feature> = garden
        .holes
        .iter()
        .map(|hole| Feature {
            a: hole.at,
            b: hole.at,
            wet: hole.moisture,
            around: hole.clearing + BEYOND,
        })
        .collect();
    features.extend(garden.furrows.iter().map(|furrow| Feature {
        a: furrow.ends[0],
        b: furrow.ends[1],
        wet: moisture(furrow.ends[0]).min(moisture(furrow.ends[1])),
        around: OUTER,
    }));

    let dirty: Vec<IVec2> = garden.beds.dirty.drain().collect();
    for tile in dirty {
        let origin = tile.as_vec2() * TILE;
        let rect = Rect::from_corners(origin, origin + TILE);
        let near: Vec<&Feature> = features
            .iter()
            .filter(|f| {
                let low = f.a.min(f.b) - f.around - WAVER;
                let high = f.a.max(f.b) + f.around + WAVER;
                low.x <= rect.max.x
                    && low.y <= rect.max.y
                    && high.x >= rect.min.x
                    && high.y >= rect.min.y
            })
            .collect();

        let mesh = if near.is_empty() {
            None
        } else {
            tile_mesh(data, &palette, origin, &near)
        };

        match (mesh, garden.beds.tiles.get(&tile).copied()) {
            (Some(mesh), Some(entity)) => {
                commands.entity(entity).insert(Mesh3d(meshes.add(mesh)));
            }
            (Some(mesh), None) => {
                let entity = commands
                    .spawn((
                        Mesh3d(meshes.add(mesh)),
                        MeshMaterial3d(soil.earth()),
                        place,
                    ))
                    .id();
                garden.beds.tiles.insert(tile, entity);
            }
            (None, Some(entity)) => {
                commands.entity(entity).despawn();
                garden.beds.tiles.remove(&tile);
            }
            (None, None) => {}
        }
    }
}

/// How much of what is close around each point of a tile is land, from 0 to 1: the earth is
/// neither spread on the water nor on a road.
fn land(data: &TerrainData, origin: Vec2, n: usize) -> Vec<f32> {
    let side = n + 1;
    let wide = side + 2 * SHORE;
    let dry: Vec<bool> = (0..wide * wide)
        .map(|k| {
            let step = Vec2::new((k % wide) as f32, (k / wide) as f32) - SHORE as f32;
            let p = origin + step * (TILE / n as f32);
            !data.is_water(p) && !data.is_road(p)
        })
        .collect();
    if dry.iter().all(|dry| *dry) {
        return vec![1.0; side * side];
    }
    let around = 2 * SHORE + 1;
    (0..side * side)
        .map(|k| {
            let first = k / side * wide + k % side;
            let count = (0..around * around)
                .filter(|near| dry[first + near / around * wide + near % around])
                .count();
            count as f32 / (around * around) as f32
        })
        .collect()
}

fn tile_mesh(
    data: &TerrainData,
    palette: &Palette,
    origin: Vec2,
    near: &[&Feature],
) -> Option<Mesh> {
    let n = (TILE / STEP).round() as usize;
    let side = n + 1;
    let mut positions = Vec::with_capacity(side * side);
    let mut colors = Vec::with_capacity(side * side);
    let mut inside = Vec::with_capacity(side * side);
    // The edge of the worked earth, lit as the flat ground it goes into: no rim shows.
    let mut level = Vec::with_capacity(side * side);
    let land = land(data, origin, n);
    for j in 0..side {
        for i in 0..side {
            let p = origin + Vec2::new(i as f32, j as f32) * (TILE / n as f32);
            let (mut d, mut wet, mut edge) = (f32::INFINITY, 0.0, f32::MIN);
            for f in near {
                let distance = f.distance(p);
                if distance < d {
                    (d, wet) = (distance, f.wet);
                }
                edge = edge.max(f.around - distance);
            }
            if d > OUTER && edge < -WAVER {
                // Not drawn: only a corner of the grid.
                positions.push([p.x, data.height_at(p) + EDGE, p.y]);
                colors.push([0.0, 0.0, 0.0, 1.0]);
                inside.push(false);
                level.push(true);
                continue;
            }
            // How far within the worked earth, whose edge wavers.
            let waver = bevy_anime_terrain::noise(p * 2.6, 61).clamp(-1.0, 1.0) * WAVER;
            let edge = edge + waver * smooth((d - OUTER) / 0.1);
            let land = land[j * side + i];
            let within = (d < OUTER || edge > 0.0) && land > 0.0;
            let around = EDGE + (AROUND - EDGE) * smooth(edge / 0.08);
            let lift = if !within {
                EDGE
            } else if d < OUTER {
                if d < CREST {
                    profile(d)
                } else {
                    profile(d).max(around)
                }
            } else {
                around
            };
            let lift = EDGE.lerp(lift, smooth(land));
            // A little lumpy, as dug by hand.
            let lumps = if within {
                bevy_anime_terrain::noise(p * 16.0, 53) * 0.005 * smooth(d / CREST)
            } else {
                0.0
            };
            positions.push([p.x, data.height_at(p) + lift + lumps, p.y]);
            colors.push(color(palette, p, d.min(OUTER), wet, edge));
            inside.push(within);
            level.push(d > OUTER && (edge < 0.12 || land < 1.0));
        }
    }
    let mut indices: Vec<u32> = vec![];
    for j in 0..n {
        for i in 0..n {
            let a = j * side + i;
            let (b, c, d) = (a + 1, a + side, a + side + 1);
            if !(inside[a] || inside[b] || inside[c] || inside[d]) {
                continue;
            }
            let [a, b, c, d] = [a as u32, b as u32, c as u32, d as u32];
            indices.extend([a, c, b, b, c, d]);
        }
    }
    if indices.is_empty() {
        return None;
    }
    let mut mesh = Mesh::new(
        PrimitiveTopology::TriangleList,
        RenderAssetUsages::default(),
    )
    .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, positions)
    .with_inserted_attribute(Mesh::ATTRIBUTE_COLOR, colors)
    .with_inserted_indices(Indices::U32(indices));
    mesh.compute_smooth_normals();
    let ground = data.normal_at(origin + TILE * 0.5).to_array();
    if let Some(VertexAttributeValues::Float32x3(normals)) =
        mesh.attribute_mut(Mesh::ATTRIBUTE_NORMAL)
    {
        for (n, level) in normals.iter_mut().zip(level) {
            if level {
                *n = ground;
            } else if n[1] < 0.0 {
                *n = [-n[0], -n[1], -n[2]];
            }
        }
    }
    Some(mesh)
}
