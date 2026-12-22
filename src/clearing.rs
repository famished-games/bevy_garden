//! The bare earth around what is planted: no grass there, so that the garden is easy to see.
//! What grew there before is remembered, and comes back when the holes are filled in.

use bevy::{platform::collections::HashMap, prelude::*};
use bevy_anime_terrain::prelude::*;

use crate::{CROP_CLEARING, Garden};

/// The amounts of grass before the garden, by place, to the millimetre.
#[derive(Default)]
pub(crate) struct Meadow(HashMap<[i32; 2], f32>);

fn key(p: Vec2) -> [i32; 2] {
    (p * 1000.0).round().as_ivec2().to_array()
}

/// How much of the grass is left at a distance from a hole: none within its clearing, all of
/// it a little farther.
fn left(distance: f32, clearing: f32, texel: f32) -> f32 {
    // The grass is drawn between the texels: those just beyond the edge must be bare too.
    let t = ((distance - clearing - texel * 0.7) / (texel * 1.2).max(0.15)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

impl Garden {
    /// The grass around a point as the holes there leave it: pulled up around each, and as it
    /// was elsewhere.
    pub(crate) fn clear_grass(&mut self, data: &mut TerrainData, at: Vec2) {
        let texel = data.texel_size();
        let margin = texel * 2.0 + 0.15;
        let reach = CROP_CLEARING + margin;
        let near: Vec<(Vec2, f32)> = self
            .holes
            .iter()
            .filter(|hole| hole.at.distance(at) <= reach * 2.0)
            .map(|hole| (hole.at, hole.clearing))
            .collect();
        let meadow = &mut self.meadow.0;
        data.edit_grass(at, reach, |p, now| {
            let kept = near
                .iter()
                .map(|(hole, clearing)| left(hole.distance(p), *clearing, texel))
                .fold(1.0, f32::min);
            if kept >= 1.0 {
                return meadow.remove(&key(p)).unwrap_or(now);
            }
            *meadow.entry(key(p)).or_insert(now) * kept
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bare_within_the_clearing() {
        for texel in [0.1, 0.25, 0.5] {
            assert!(left(1.0 + texel * 0.7, 1.0, texel) < 1e-6);
            assert!(left(1.0 + texel * 2.0 + 0.15, 1.0, texel) > 1.0 - 1e-6);
        }
    }
}
