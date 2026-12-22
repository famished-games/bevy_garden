//! The plants, as modelled in Blender: see `blender/`. A file for each kind, and in it a mesh
//! for each stage in a few variants, and what is picked. The names of the materials say what
//! the faces are; the leaves take the greens of the terrain, in crop.wesl.

use bevy::{
    asset::{AssetPath, RenderAssetUsages},
    gltf::{Gltf, GltfLoaderSettings, GltfMaterial, GltfMesh, GltfNode},
    mesh::{
        Indices, MeshCompressionArgs, MeshVertexAttribute, PrimitiveTopology,
        VertexAttributeValues, VertexFormat,
    },
    platform::collections::HashMap,
    prelude::*,
    shape::Aabb3d,
};

use crate::{CropKind, Stage};

/// Where the models of the plants are: the folder of `carrot.glb`, `tomato.glb`,
/// `pumpkin.glb` and `sunflower.glb`, as an asset path. Those of this crate, unless a game
/// inserts its own before [`GardenPlugin`](crate::GardenPlugin).
#[derive(Resource, Clone, Debug)]
pub struct CropModels(pub String);

impl Default for CropModels {
    fn default() -> Self {
        Self("embedded://bevy_garden/models".into())
    }
}

/// How many different plants there are of each kind, at each stage.
pub(crate) const VARIANTS: usize = 3;

/// What the shader reads of each vertex besides its place, normal and colour: see crop.wesl.
pub(crate) const LOOK: MeshVertexAttribute =
    MeshVertexAttribute::new("Crop_Look", 0x6372_6F70, VertexFormat::Float32x4);

/// What a face is. Same numbers in crop.wesl.
#[derive(Clone, Copy, Debug, PartialEq)]
enum Surface {
    Solid,
    /// Thin: the sun comes through.
    Petal,
    Leaf,
    /// Green as a leaf, but only bends with the plant.
    Stem,
}

/// What stands still in the wind.
const STILL: [&str; 2] = ["wood", "pumpkin"];

/// How the faces of a material are painted.
#[derive(Clone, Copy, Debug, PartialEq)]
struct Paint {
    surface: Surface,
    /// Linear. Of what is green: how far from the first green of the grass to the second, then
    /// from there to its shade. crop.wesl mixes them, and `blender/look.py`, to be seen there.
    color: Vec3,
    /// Moved by the wind.
    moves: bool,
}

impl Paint {
    /// By the name of the material, up to the first dot, as Blender adds numbers after it.
    /// `own`: the colour it has in the file.
    fn of(name: &str, own: Vec3) -> Self {
        let name = name.split('.').next().unwrap_or(name).to_lowercase();
        let (what, which) = name.split_once('_').unwrap_or((&name, ""));
        let green = match which {
            "light" => Vec3::new(0.6, 0.0, 0.0),
            "dark" => Vec3::new(0.0, 0.65, 0.0),
            _ => Vec3::new(0.0, 0.15, 0.0),
        };
        let (surface, color) = match what {
            "leaf" => (Surface::Leaf, green),
            "stem" => (Surface::Stem, Vec3::new(0.3, 0.0, 0.0)),
            "petal" => (Surface::Petal, own),
            _ => (Surface::Solid, own),
        };
        Self {
            surface,
            color,
            moves: !STILL.contains(&what),
        }
    }
}

/// Puts the parts of a plant, one for each material, in a single mesh.
#[derive(Default)]
struct Painter {
    positions: Vec<Vec3>,
    normals: Vec<Vec3>,
    /// Then the tone: 0.5, lighter above, darker below.
    colors: Vec<[f32; 4]>,
    /// What it is, how far along its stroke, from 0 at its foot, and whether it moves.
    looks: Vec<[f32; 3]>,
    indices: Vec<u32>,
}

impl Painter {
    fn add(&mut self, mesh: &Mesh, paint: Paint) -> Result<(), String> {
        if mesh.primitive_topology() != PrimitiveTopology::TriangleList {
            return Err("made of something else than triangles".into());
        }
        let of = |attribute: MeshVertexAttribute| {
            mesh.attribute(attribute)
                .and_then(VertexAttributeValues::as_float3)
        };
        let positions = of(Mesh::ATTRIBUTE_POSITION).ok_or("no positions")?;
        let normals = of(Mesh::ATTRIBUTE_NORMAL).ok_or("no normals")?;
        let uvs = match mesh.attribute(Mesh::ATTRIBUTE_UV_0) {
            Some(VertexAttributeValues::Float32x2(uvs)) => Some(uvs),
            _ => None,
        };
        let tones = match mesh.attribute(Mesh::ATTRIBUTE_COLOR) {
            Some(VertexAttributeValues::Float32x4(tones)) => Some(tones),
            _ => None,
        };
        let first = self.positions.len() as u32;
        match mesh.indices() {
            Some(indices) => (self.indices).extend(indices.iter().map(|i| first + i as u32)),
            None => self.indices.extend(first..first + positions.len() as u32),
        }
        for i in 0..positions.len() {
            let tone = tones.map_or(0.5, |tones| tones[i][0]);
            // Up is down in the files.
            let along = uvs.map_or(1.0, |uvs| 1.0 - uvs[i][1]);
            self.positions.push(positions[i].into());
            self.normals
                .push(Vec3::from(normals[i]).normalize_or(Vec3::Y));
            self.colors.push(paint.color.extend(tone).into());
            let moves = if paint.moves { 1.0 } else { 0.0 };
            self.looks.push([paint.surface as u32 as f32, along, moves]);
        }
        Ok(())
    }

    /// `response`: how much it moves in the wind, against the grass.
    fn mesh(self, response: f32) -> Result<Mesh, String> {
        if self.indices.is_empty() {
            return Err("empty".into());
        }
        let low = self.positions.iter().copied().fold(Vec3::MAX, Vec3::min);
        let high = self.positions.iter().copied().fold(Vec3::MIN, Vec3::max);
        let top = high.y;
        let side = self.positions.iter().map(|p| p.xz().length());
        let side = side.fold(0.0, f32::max);
        // As far as its own shadow may fall on itself: as `root` in plant.wesl.
        let shadow = side.hypot(top * 0.5) * 2.2;
        let looks: Vec<_> = self
            .looks
            .iter()
            .map(|[surface, along, moves]| [*surface, *along, moves * response, shadow])
            .collect();
        let mut room = Vec3::ZERO;
        if response > 0.0 {
            // As far as `swayed` goes in the strongest gusts; and leaves nod.
            let bend = response * top * top * 1.8;
            room = Vec3::new(bend, 0.004 + 0.05 * top, bend);
        }
        let seen = Aabb3d::from_min_max(low - room, high + room);
        let mut mesh = Mesh::new(
            PrimitiveTopology::TriangleList,
            RenderAssetUsages::default(),
        )
        .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, self.positions)
        .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, self.normals)
        .with_inserted_attribute(Mesh::ATTRIBUTE_COLOR, self.colors)
        .with_inserted_attribute(LOOK, looks)
        .with_inserted_indices(Indices::U32(self.indices));
        mesh.final_aabb = Some(seen);
        Ok(mesh)
    }
}

/// The files of the plants, until they are read.
#[derive(Resource)]
pub(crate) struct Files(HashMap<CropKind, Handle<Gltf>>);

pub(crate) fn load(mut commands: Commands, models: Res<CropModels>, server: Res<AssetServer>) {
    let folder = AssetPath::parse(&models.0);
    // Only read here, and the same way however the game loads its own.
    let settings = |settings: &mut GltfLoaderSettings| {
        settings.load_meshes = RenderAssetUsages::MAIN_WORLD;
        settings.convert_coordinates = Some(default());
        settings.mesh_compression = Some(MeshCompressionArgs::none());
    };
    let files = CropKind::ALL
        .iter()
        .map(|&kind| {
            let file = folder.resolve(&AssetPath::parse(&format!("{}.glb", kind.file())));
            let loader = server.load_builder().with_settings(settings);
            (kind, loader.load(file))
        })
        .collect();
    commands.insert_resource(Files(files));
}

/// Everything that is modelled of a kind.
pub(crate) struct Model {
    pub stages: HashMap<Stage, Vec<Mesh>>,
    pub produce: Mesh,
}

/// Reads the files, once loaded.
#[derive(bevy::ecs::system::SystemParam)]
pub(crate) struct Library<'w> {
    files: Res<'w, Files>,
    server: Res<'w, AssetServer>,
    gltfs: Res<'w, Assets<Gltf>>,
    nodes: Res<'w, Assets<GltfNode>>,
    meshes: Res<'w, Assets<GltfMesh>>,
    materials: Res<'w, Assets<GltfMaterial>>,
}

impl Library<'_> {
    /// `None` while it is loading.
    pub(crate) fn read(
        &self,
        kind: CropKind,
        meshes: &Assets<Mesh>,
    ) -> Option<Result<Model, String>> {
        let file = &self.files.0[&kind];
        if self
            .server
            .recursive_dependency_load_state(file)
            .is_failed()
        {
            return Some(Err("not found, or not a glTF".into()));
        }
        if !self.server.is_loaded_with_dependencies(file) {
            return None;
        }
        let gltf = self.gltfs.get(file)?;
        let mesh = |name: String, response: f32| {
            let node = gltf
                .named_nodes
                .get(name.as_str())
                .and_then(|node| self.nodes.get(node))
                .ok_or(format!("no object `{name}`"))?;
            self.join(gltf, node, meshes)
                .and_then(|painter| painter.mesh(response))
                .map_err(|reason| format!("`{name}`: {reason}"))
        };
        let read = || {
            let mut stages = HashMap::default();
            for stage in Stage::ALL {
                let variants = (0..VARIANTS)
                    .map(|i| {
                        let name = format!("{}_{}_{i}", kind.file(), stage.file());
                        mesh(name, kind.response())
                    })
                    .collect::<Result<Vec<_>, _>>()?;
                stages.insert(stage, variants);
            }
            let produce = mesh(format!("{}_produce", kind.file()), 0.0)?;
            Ok(Model { stages, produce })
        };
        Some(read())
    }

    fn join(&self, gltf: &Gltf, node: &GltfNode, meshes: &Assets<Mesh>) -> Result<Painter, String> {
        let parts = node.mesh.as_ref().and_then(|mesh| self.meshes.get(mesh));
        let mut painter = Painter::default();
        for part in &parts.ok_or("no mesh")?.primitives {
            let material = part.material.as_ref().ok_or("faces without a material")?;
            let mut names = gltf.named_materials.iter();
            let (name, _) = names
                .find(|(_, named)| *named == material)
                .ok_or("a material without a name of its own")?;
            let own = self
                .materials
                .get(material)
                .ok_or("a material is missing")?;
            let paint = Paint::of(name, own.base_color.to_linear().to_vec3());
            let mesh = meshes.get(&part.mesh).ok_or("a mesh is missing")?;
            painter.add(mesh, paint)?;
        }
        Ok(painter)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use bevy::{
        asset::UnapprovedPathMode, ecs::system::RunSystemOnce, gltf::GltfPlugin, mesh::MeshPlugin,
        world_serialization::WorldSerializationPlugin,
    };

    /// The models loaded as the game does, from this crate, or from the folder `MODELS`.
    fn loaded() -> App {
        let own = concat!(env!("CARGO_MANIFEST_DIR"), "/src/models");
        let folder = std::env::var("MODELS").unwrap_or(own.into());
        let mut app = App::new();
        app.add_plugins((
            MinimalPlugins,
            AssetPlugin {
                unapproved_path_mode: UnapprovedPathMode::Allow,
                ..default()
            },
            WorldSerializationPlugin,
            MeshPlugin,
            GltfPlugin::default(),
        ))
        .insert_resource(CropModels(folder.replace('\\', "/")))
        .add_systems(Startup, load);
        app.finish();
        app.cleanup();
        let ready = |library: Library, meshes: Res<Assets<Mesh>>| {
            let mut kinds = CropKind::ALL.into_iter();
            kinds.all(|kind| library.read(kind, &meshes).is_some())
        };
        for _ in 0..4000 {
            app.update();
            if app.world_mut().run_system_once(ready).unwrap() {
                return app;
            }
            std::thread::sleep(std::time::Duration::from_millis(2));
        }
        panic!("the models never load");
    }

    fn positions(mesh: &Mesh) -> &[[f32; 3]] {
        let values = mesh.attribute(Mesh::ATTRIBUTE_POSITION).unwrap();
        values.as_float3().unwrap()
    }

    /// Every plant is there, about as tall as said, three different ones each time, and does
    /// not cost too much.
    #[test]
    fn models_are_complete() {
        let mut wrong = vec![];
        let read = |library: Library, meshes: Res<Assets<Mesh>>| {
            CropKind::ALL.map(|kind| library.read(kind, &meshes).unwrap())
        };
        let models = loaded().world_mut().run_system_once(read).unwrap();
        for (kind, model) in CropKind::ALL.into_iter().zip(models) {
            let model = match model {
                Ok(model) => model,
                Err(reason) => {
                    wrong.push(format!("{}.glb: {reason}", kind.file()));
                    continue;
                }
            };
            for (stage, budget) in Stage::ALL.into_iter().zip([80, 400, 1000, 1800]) {
                let tall = kind.height(stage);
                let variants = &model.stages[&stage];
                for (i, mesh) in variants.iter().enumerate() {
                    let name = format!("{}_{}_{i}", kind.file(), stage.file());
                    let triangles = mesh.indices().unwrap().len() / 3;
                    if triangles > budget {
                        wrong.push(format!("{name}: {triangles} triangles"));
                    }
                    let top = positions(mesh).iter().map(|p| p[1]).fold(0.0, f32::max);
                    if !(0.79..1.21).contains(&(top / tall)) {
                        wrong.push(format!("{name}: {top:.2} m tall, not {tall}"));
                    }
                    if variants[..i]
                        .iter()
                        .any(|v| positions(v) == positions(mesh))
                    {
                        wrong.push(format!("{name}: as another one"));
                    }
                }
            }
            let triangles = model.produce.indices().unwrap().len() / 3;
            if triangles > 500 {
                wrong.push(format!("{}_produce: {triangles} triangles", kind.file()));
            }
        }
        assert!(wrong.is_empty(), "\n{}", wrong.join("\n"));
    }

    /// Blender shows the greens the game gives to the leaves, with the grass of the examples at
    /// least: see `GRASS` in `blender/look.py`.
    #[test]
    fn greens_are_those_of_blender() {
        let linear = |r, g, b| Color::srgb_u8(r, g, b).to_linear().to_vec3();
        let [a, b] = [linear(0x5D, 0xAE, 0x3C), linear(0x9E, 0xD0, 0x43)];
        let shade = linear(0x2A, 0x7A, 0x4C);
        let colors = |gltfs: Res<Assets<Gltf>>, materials: Res<Assets<GltfMaterial>>| {
            let named = gltfs.iter().flat_map(|(_, gltf)| &gltf.named_materials);
            named
                .map(|(name, material)| {
                    let color = materials.get(material).unwrap().base_color;
                    (name.to_string(), color.to_linear().to_vec3())
                })
                .collect::<Vec<_>>()
        };
        let mut compared = 0;
        for (name, shown) in loaded().world_mut().run_system_once(colors).unwrap() {
            let paint = Paint::of(&name, shown);
            if !matches!(paint.surface, Surface::Solid | Surface::Petal) {
                // As crop.wesl mixes them.
                let green = a.lerp(b, paint.color.x).lerp(shade, paint.color.y);
                assert!(green.distance(shown) < 0.005, "{name}: {shown}");
                compared += 1;
            }
        }
        assert!(compared >= 4, "{compared} greens");
    }

    /// From 0 at its foot to 1 at its tip. Up is down in the files.
    #[test]
    fn strokes_start_at_their_foot() {
        let blade = Mesh::new(
            PrimitiveTopology::TriangleList,
            RenderAssetUsages::default(),
        )
        .with_inserted_attribute(
            Mesh::ATTRIBUTE_POSITION,
            vec![[0.0, 0.0, 0.0], [0.1, 0.0, 0.0], [0.0, 0.4, 0.0]],
        )
        .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, vec![[0.0, 0.0, 1.0]; 3])
        .with_inserted_attribute(
            Mesh::ATTRIBUTE_UV_0,
            vec![[0.0, 1.0], [1.0, 1.0], [0.5, 0.0]],
        );
        let mut painter = Painter::default();
        painter.add(&blade, Paint::of("leaf", Vec3::ONE)).unwrap();
        let [foot, tip] = [[2.0, 0.0, 1.0], [2.0, 1.0, 1.0]];
        assert_eq!(painter.looks, [foot, foot, tip]);
        assert_eq!(painter.indices, [0, 1, 2]);
    }

    #[test]
    fn names_say_what_faces_are() {
        let own = Vec3::new(0.9, 0.1, 0.0);
        let [plain, light] = [Vec3::new(0.0, 0.15, 0.0), Vec3::new(0.6, 0.0, 0.0)];
        let [dark, stem] = [Vec3::new(0.0, 0.65, 0.0), Vec3::new(0.3, 0.0, 0.0)];
        for (name, surface, color, moves) in [
            ("leaf", Surface::Leaf, plain, true),
            ("Leaf_Light.002", Surface::Leaf, light, true),
            ("leaf_dark", Surface::Leaf, dark, true),
            ("stem", Surface::Stem, stem, true),
            ("petal_dark", Surface::Petal, own, true),
            ("tomato_green", Surface::Solid, own, true),
            ("wood", Surface::Solid, own, false),
            ("pumpkin_stalk", Surface::Solid, own, false),
        ] {
            let wanted = Paint {
                surface,
                color,
                moves,
            };
            assert_eq!(Paint::of(name, own), wanted, "{name}");
        }
    }

    /// Numbers written on both sides.
    #[test]
    fn surfaces_are_those_of_the_shader() {
        let wesl = include_str!("shaders/crop.wesl");
        for (name, surface) in [
            ("SOLID", Surface::Solid),
            ("PETAL", Surface::Petal),
            ("LEAF", Surface::Leaf),
            ("STEM", Surface::Stem),
        ] {
            let line = format!("const {name}: u32 = {}u;", surface as u32);
            assert!(wesl.contains(&line), "{line}");
        }
    }
}
