//! The materials of the garden's earth and water, and the meshes of its water and of the
//! basins where water comes up. The earth itself is drawn in beds.rs.

use std::f32::consts::{PI, TAU};

use bevy::{
    asset::RenderAssetUsages,
    mesh::{Indices, PrimitiveTopology},
    prelude::*,
};
use bevy_anime_terrain::prelude::*;

use crate::{beds::WATER_LIFT, palette::Palette};

/// The earth, painted on its vertices; the water; the stones of the basins.
#[derive(Resource)]
pub(crate) struct Soil {
    earth: Handle<StandardMaterial>,
    water: Handle<StandardMaterial>,
    stone: Handle<StandardMaterial>,
}

impl Soil {
    pub(crate) fn earth(&self) -> Handle<StandardMaterial> {
        self.earth.clone()
    }

    pub(crate) fn water(&self) -> Handle<StandardMaterial> {
        self.water.clone()
    }

    pub(crate) fn stone(&self) -> Handle<StandardMaterial> {
        self.stone.clone()
    }
}

pub(crate) fn make_soil(mut commands: Commands, mut materials: ResMut<Assets<StandardMaterial>>) {
    let earth = materials.add(StandardMaterial {
        base_color: Color::WHITE,
        perceptual_roughness: 1.0,
        ..default()
    });
    let water = materials.add(StandardMaterial {
        base_color: Color::srgba(0.55, 0.82, 0.88, 0.8),
        alpha_mode: AlphaMode::Blend,
        perceptual_roughness: 0.12,
        reflectance: 0.6,
        double_sided: true,
        cull_mode: None,
        ..default()
    });
    let stone = materials.add(StandardMaterial {
        base_color: Color::WHITE,
        perceptual_roughness: 0.95,
        ..default()
    });
    commands.insert_resource(Soil {
        earth,
        water,
        stone,
    });
}

/// The water takes the colours of the terrain's, clear as it is shallow.
pub(crate) fn paint_water(
    palette: Option<Res<Palette>>,
    soil: Res<Soil>,
    mut materials: ResMut<Assets<StandardMaterial>>,
) {
    let Some(palette) = palette.filter(|palette| palette.is_added()) else {
        return;
    };
    if let Some(mut water) = materials.get_mut(&soil.water) {
        let c = palette.shallow.lerp(palette.water, 0.3);
        water.base_color = Color::linear_rgba(c.x, c.y, c.z, 0.85);
    }
}

/// Flat, facing up, the colour of its material: the normals of a water mesh.
fn water(positions: Vec<[f32; 3]>, indices: Vec<u32>) -> Mesh {
    let normals = vec![[0.0, 1.0, 0.0]; positions.len()];
    Mesh::new(
        PrimitiveTopology::TriangleList,
        RenderAssetUsages::default(),
    )
    .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, positions)
    .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, normals)
    .with_inserted_indices(Indices::U32(indices))
}

/// The water standing in a hole, under its banks: local to the hole, as it is shown, spread
/// to its size by its scale.
pub(crate) fn hole_water(data: &TerrainData, at: Vec2) -> Mesh {
    let base = data.height_at(at);
    let sides = 16;
    let mut positions = vec![[0.0, WATER_LIFT, 0.0]];
    let mut indices = vec![];
    for ring in 1..=2u32 {
        let radius = 0.055 * ring as f32;
        for side in 0..sides {
            let a = side as f32 / sides as f32 * TAU;
            let p = Vec2::from_angle(a) * radius;
            positions.push([p.x, data.height_at(at + p) - base + WATER_LIFT, p.y]);
        }
    }
    for side in 0..sides {
        let next = (side + 1) % sides;
        indices.extend([0, 1 + next, 1 + side]);
        let (a, b) = (1 + side, 1 + next);
        let (c, d) = (1 + sides + side, 1 + sides + next);
        indices.extend([a, b, c, b, d, c]);
    }
    water(positions, indices)
}

/// The water running along a furrow, under its banks: along +X about its middle, as it is
/// shown, run its length by its scale.
pub(crate) fn furrow_water(data: &TerrainData, from: Vec2, at: Vec2) -> Mesh {
    let middle = (from + at) * 0.5;
    let base = data.height_at(middle);
    let along = (at - from).normalize_or(Vec2::X);
    let side = along.perp();
    let half = from.distance(at) * 0.5;
    let steps = 8;
    let across = [-0.075, 0.0, 0.075];
    let mut positions = vec![];
    let mut indices = vec![];
    for step in 0..=steps {
        let x = -half + 2.0 * half * step as f32 / steps as f32;
        for &z in &across {
            let p = middle + along * x + side * z;
            positions.push([x, data.height_at(p) - base + WATER_LIFT, z]);
        }
    }
    let width = across.len() as u32;
    for step in 0..steps {
        for k in 0..width - 1 {
            let a = step * width + k;
            let (b, c, d) = (a + 1, a + width, a + width + 1);
            indices.extend([a, b, c, b, d, c]);
        }
    }
    water(positions, indices)
}

/// Round stones, each its own colour on its vertices.
struct Stones {
    positions: Vec<Vec3>,
    normals: Vec<Vec3>,
    colors: Vec<[f32; 4]>,
    indices: Vec<u32>,
    rng: u32,
}

impl Stones {
    fn new(seed: u32) -> Self {
        Self {
            positions: vec![],
            normals: vec![],
            colors: vec![],
            indices: vec![],
            rng: seed.wrapping_mul(2_654_435_761).wrapping_add(12345),
        }
    }

    fn range(&mut self, low: f32, high: f32) -> f32 {
        self.rng ^= self.rng << 13;
        self.rng ^= self.rng >> 17;
        self.rng ^= self.rng << 5;
        low + (high - low) * (self.rng >> 8) as f32 / (1u32 << 24) as f32
    }

    /// `height`: how tall it is for its radius.
    fn ball(&mut self, center: Vec3, radius: f32, height: f32, color: u32) {
        let [_, r, g, b] = color.to_be_bytes();
        let color = Color::srgb_u8(r, g, b).to_linear().to_vec3() * self.range(0.94, 1.06);
        let (rings, sides) = (8, 12);
        let first = self.positions.len() as u32;
        for ring in 0..=rings {
            let v = ring as f32 / rings as f32 * PI;
            for side in 0..=sides {
                let (s, c) = (side as f32 / sides as f32 * TAU).sin_cos();
                let out = Vec3::new(v.sin() * c, -v.cos(), v.sin() * s);
                self.positions
                    .push(center + out * radius * Vec3::new(1.0, height, 1.0));
                self.normals
                    .push((out / Vec3::new(1.0, height, 1.0)).normalize_or(Vec3::Y));
                self.colors.push(color.extend(1.0).into());
            }
        }
        for ring in 0..rings {
            for side in 0..sides {
                let a = first + ring * (sides + 1) + side;
                let (b, c, d) = (a + 1, a + sides + 1, a + sides + 2);
                self.indices.extend([a, c, b, b, c, d]);
            }
        }
    }

    fn mesh(self) -> Mesh {
        Mesh::new(
            PrimitiveTopology::TriangleList,
            RenderAssetUsages::default(),
        )
        .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, self.positions)
        .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, self.normals)
        .with_inserted_attribute(Mesh::ATTRIBUTE_COLOR, self.colors)
        .with_inserted_indices(Indices::U32(self.indices))
    }
}

/// A ring of stones round a little pool, where water comes up: local to its middle.
pub(crate) fn basin_mesh(at: Vec2) -> Mesh {
    const STONES: [u32; 3] = [0xB8B2A2, 0xA6A496, 0xC8C0AC];
    let mut b = Stones::new((at.x * 977.0) as i32 as u32 ^ (at.y * 613.0) as i32 as u32);
    let count = 9;
    let turn = b.range(0.0, TAU);
    for i in 0..count {
        let a = turn + i as f32 / count as f32 * TAU + b.range(-0.12, 0.12);
        let r = 0.25 + b.range(-0.015, 0.015);
        let size = b.range(0.08, 0.11);
        let center = Vec3::new(a.cos() * r, size * 0.5, a.sin() * r);
        let squash = b.range(0.6, 0.85);
        b.ball(center, size, squash, STONES[i % 3]);
    }
    // Its bottom: wet earth.
    b.ball(Vec3::ZERO, 0.24, 0.25, 0x7A5A40);
    b.mesh()
}

/// The pool in it.
pub(crate) fn basin_water() -> Mesh {
    let sides = 14;
    let mut positions = vec![[0.0, 0.07, 0.0]];
    let mut indices = vec![];
    for side in 0..sides {
        let a = side as f32 / sides as f32 * TAU;
        positions.push([a.cos() * 0.23, 0.07, a.sin() * 0.23]);
        indices.extend([0, 1 + (side + 1) % sides, 1 + side]);
    }
    water(positions, indices)
}
