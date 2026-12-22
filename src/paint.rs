//! The material of the plants: the light and the colours of the terrain, as its grass and its
//! trees have them.

use bevy::{
    mesh::MeshVertexBufferLayoutRef,
    pbr::{MaterialPipeline, MaterialPipelineKey},
    prelude::*,
    render::render_resource::{
        AsBindGroup, RenderPipelineDescriptor, SpecializedMeshPipelineError,
    },
    shader::ShaderRef,
};
use bevy_anime_terrain::{StyleUniform, prelude::*};

use crate::{Garden, models::LOOK};

const CROP_SHADER: &str = "embedded://bevy_garden/shaders/crop.wesl";

#[derive(Asset, AsBindGroup, TypePath, Clone, Debug)]
pub(crate) struct CropMaterial {
    #[uniform(0)]
    style: StyleUniform,
}

impl Material for CropMaterial {
    fn vertex_shader() -> ShaderRef {
        CROP_SHADER.into()
    }

    fn fragment_shader() -> ShaderRef {
        CROP_SHADER.into()
    }

    fn prepass_vertex_shader() -> ShaderRef {
        CROP_SHADER.into()
    }

    fn prepass_fragment_shader() -> ShaderRef {
        CROP_SHADER.into()
    }

    fn specialize(
        _: &MaterialPipeline,
        descriptor: &mut RenderPipelineDescriptor,
        layout: &MeshVertexBufferLayoutRef,
        _: MaterialPipelineKey<Self>,
    ) -> Result<(), SpecializedMeshPipelineError> {
        descriptor.vertex.buffers = vec![layout.0.get_layout(&[
            Mesh::ATTRIBUTE_POSITION.at_shader_location(0),
            Mesh::ATTRIBUTE_NORMAL.at_shader_location(1),
            Mesh::ATTRIBUTE_COLOR.at_shader_location(2),
            LOOK.at_shader_location(3),
        ])?];
        // Leaves are thin sheets.
        descriptor.primitive.cull_mode = None;
        Ok(())
    }
}

/// The one material of all the plants.
#[derive(Resource)]
pub(crate) struct CropPaint(pub Handle<CropMaterial>);

/// Made once the terrain is there, then kept in its style.
pub(crate) fn follow_style(
    mut commands: Commands,
    paint: Option<Res<CropPaint>>,
    garden: Res<Garden>,
    terrains: Query<(Entity, Ref<AnimeTerrainStyle>, &TerrainData)>,
    mut materials: ResMut<Assets<CropMaterial>>,
    mut followed: Local<Option<Entity>>,
) {
    let Some((terrain, style, data)) = garden
        .terrain()
        .and_then(|entity| terrains.get(entity).ok())
    else {
        return;
    };
    // The style of another terrain may be older than its ground: it has not just changed.
    let another = followed.replace(terrain) != Some(terrain);
    let Some(paint) = paint else {
        commands.insert_resource(CropPaint(materials.add(CropMaterial {
            style: StyleUniform::new(&style, data, TerrainView::Normal),
        })));
        return;
    };
    if (another || style.is_changed())
        && let Some(mut material) = materials.get_mut(&paint.0)
    {
        material.style = StyleUniform::new(&style, data, TerrainView::Normal);
    }
}
