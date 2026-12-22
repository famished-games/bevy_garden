//! The colours of the garden, taken from the style of the terrain, so that it is painted as
//! the rest: its earth is the terrain's dirt, turned over; its leaves, the greens of its
//! grass; its water, the terrain's own.

use bevy::prelude::*;
use bevy_anime_terrain::prelude::*;

use crate::Garden;

/// In linear colour.
#[derive(Resource, Clone, Debug)]
pub(crate) struct Palette {
    /// The terrain's bare ground: the edge of the beds fades into it.
    pub dirt: [Vec3; 2],
    /// Earth turned over: darker, warmer.
    pub turned: Vec3,
    /// The greens of the grass.
    pub grass: [Vec3; 2],
    pub water: Vec3,
    pub shallow: Vec3,
}

fn linear(color: Color) -> Vec3 {
    color.to_linear().to_vec3()
}

fn srgb(r: f32, g: f32, b: f32) -> Vec3 {
    linear(Color::srgb(r, g, b))
}

impl Palette {
    pub(crate) fn of(style: &AnimeTerrainStyle) -> Self {
        let dirt = [linear(style.dirt[0]), linear(style.dirt[1])];
        // A warm brown, with a little of the dirt's own hue.
        let turned = srgb(0.5, 0.34, 0.23).lerp(dirt[1], 0.12);
        Self {
            dirt,
            turned,
            grass: [linear(style.grass[0]), linear(style.grass[1])],
            water: linear(style.water),
            shallow: linear(style.shallow_water),
        }
    }
}

/// Once the terrain is there: its style, or the default one.
pub(crate) fn find_palette(
    mut commands: Commands,
    palette: Option<Res<Palette>>,
    garden: Res<Garden>,
    styles: Query<&AnimeTerrainStyle>,
) {
    let (None, Some(terrain)) = (palette, garden.terrain()) else {
        return;
    };
    let style = styles.get(terrain).cloned().unwrap_or_default();
    commands.insert_resource(Palette::of(&style));
}
