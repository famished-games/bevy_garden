//! What the examples share: the look of the meadow, its light, its bushes and its pines, and
//! how pictures are taken without any window.

use std::{env, fs, path::Path, time::Duration};

use bevy::{
    app::ScheduleRunnerPlugin,
    asset::UnapprovedPathMode,
    camera::RenderTarget,
    core_pipeline::tonemapping::Tonemapping,
    light::CascadeShadowConfigBuilder,
    prelude::*,
    render::{
        RenderPlugin,
        render_resource::{TextureFormat, TextureUsages},
        view::screenshot::{Screenshot, save_to_disk},
    },
    time::TimeUpdateStrategy,
    window::ExitCondition,
    winit::WinitPlugin,
};
use bevy_anime_terrain::{Crown, EditGrid, prelude::*};

/// Seconds the clouds have been drifting: then no shadow of theirs falls on the plants.
const SKY: f32 = 110.0;

/// Bevy with its window; or without any to take pictures, the time then standing still until
/// [`TimeUpdateStrategy`] says how long a frame lasts: the same picture each time.
pub fn app(pictures: bool) -> App {
    let mut plugins = DefaultPlugins.set(AssetPlugin {
        // Models may be read anywhere.
        unapproved_path_mode: UnapprovedPathMode::Allow,
        ..default()
    });
    let mut app = App::new();
    if pictures {
        plugins = plugins
            .set(WindowPlugin {
                primary_window: None,
                exit_condition: ExitCondition::DontExit,
                ..default()
            })
            // Nothing is drawn without its shader: no plant missing from the picture.
            .set(RenderPlugin {
                synchronous_pipeline_compilation: true,
                ..default()
            })
            .disable::<WinitPlugin>();
        app.add_plugins((plugins, ScheduleRunnerPlugin::run_loop(Duration::ZERO)))
            .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::ZERO));
    } else {
        app.add_plugins(plugins.set(WindowPlugin {
            primary_window: Some(Window {
                title: "bevy_garden".into(),
                ..default()
            }),
            ..default()
        }));
    }
    app.add_plugins(AnimeTerrainPlugin)
        .add_systems(Startup, |mut time: ResMut<Time<Virtual>>| {
            time.advance_by(Duration::from_secs_f32(SKY));
        });
    app
}

pub fn hex(color: u32) -> Color {
    let [_, r, g, b] = color.to_be_bytes();
    Color::srgb_u8(r, g, b)
}

/// The numbers of a variable of the environment, if there are as many as asked.
pub fn numbers<const N: usize>(variable: &str) -> Option<[f32; N]> {
    let text = env::var(variable).ok()?;
    let numbers: Vec<f32> = text
        .split([' ', ',', 'x'])
        .filter_map(|n| n.parse().ok())
        .collect();
    numbers.try_into().ok()
}

/// Of the pictures, in pixels.
pub fn size() -> [f32; 2] {
    numbers("SIZE").unwrap_or([1600.0, 900.0])
}

/// A sunny meadow, under a low sun: the one the plants were painted for. Blender has the same:
/// see blender/look.py.
pub fn style() -> AnimeTerrainStyle {
    AnimeTerrainStyle {
        grass: [hex(0x5DAE3C), hex(0x9ED043)],
        grass_shadow: hex(0x2A7A4C),
        grass_highlight: hex(0xC8E85A),
        dirt: [hex(0xE6D6AE), hex(0xD6C298)],
        water: hex(0x1C7CC0),
        shallow_water: hex(0x5CD6D8),
        haze: hex(0xBFE4F4),
        haze_range: Vec2::new(300.0, 1600.0),
        sky: hex(0x1E7FD6),
        clouds: 0.55,
        sun: numbers("SUN").map_or(Vec2::new(-150.0, 14.0), Vec2::from_array),
        glow: 0.5,
        rays: 0.6,
        horizon: Horizon::Islands,
        horizon_height: 0.5,
        ..default()
    }
}

pub fn grass() -> ScatterLayer {
    ScatterLayer {
        density: 18.0,
        height: 0.45,
        ..default()
    }
}

/// Bushes, only at these places.
pub fn bushes(places: &[Vec2]) -> ScatterLayer {
    let design = TreeDesign {
        crown: Crown::Round,
        height: 1.8,
        trunk: 0.1,
        trunk_radius: 0.08,
        lean: 0.2,
        width: 2.6,
        widest: 0.3,
        clumps: 7,
        clump_size: 0.6,
        roughness: 0.4,
        leaves: 0.8,
        seed: 2,
    };
    trees(places, [0x2F6E3C, 0x3B7D40, 0x2A6438], 0x6A4C3A, design)
}

/// Pines, only at these places.
pub fn pines(places: &[Vec2]) -> ScatterLayer {
    let design = TreeDesign {
        crown: Crown::Cone,
        height: 8.0,
        trunk: 1.2,
        trunk_radius: 0.2,
        lean: 0.25,
        width: 4.0,
        widest: 0.35,
        clumps: 8,
        clump_size: 0.5,
        roughness: 0.4,
        leaves: 0.7,
        seed: 4,
    };
    trees(places, [0x2C5A3A, 0x35663E, 0x284F36], 0x5A4030, design)
}

fn trees(places: &[Vec2], tints: [u32; 3], center: u32, design: TreeDesign) -> ScatterLayer {
    let mut painted = EditGrid::new(0.5);
    for place in places {
        for (cell, _) in painted.around(*place, 0.8) {
            painted.set(cell, 127);
        }
    }
    ScatterLayer {
        density: 0.5,
        coverage: 0.0,
        size_variation: 0.2,
        wind_response: 0.1,
        tints: tints.map(hex),
        center: hex(center),
        painted,
        ..ScatterLayer::tree(design)
    }
}

/// The sun, its shadows as sharp as in a game with a far view.
pub fn sun() -> impl Bundle {
    (
        DirectionalLight {
            shadow_maps_enabled: true,
            illuminance: 6000.0,
            ..default()
        },
        CascadeShadowConfigBuilder {
            maximum_distance: 480.0,
            ..default()
        }
        .build(),
        StyledSun,
    )
}

/// What the camera draws in, when there is no window.
#[derive(Resource)]
pub struct Picture(Handle<Image>);

impl Picture {
    /// Saves what is drawn in this frame, in a folder which may not exist yet.
    pub fn save<'a>(&self, commands: &'a mut Commands, path: String) -> EntityCommands<'a> {
        if let Some(folder) = Path::new(&path).parent() {
            fs::create_dir_all(folder).expect("the folder of the pictures cannot be made");
        }
        let mut picture = commands.spawn(Screenshot::image(self.0.clone()));
        picture.observe(save_to_disk(path));
        picture
    }
}

/// A camera for the terrain.
pub fn camera(commands: &mut Commands, images: &mut Assets<Image>, pictures: bool) -> Entity {
    let mut camera = commands.spawn((
        Camera3d::default(),
        Tonemapping::Linear,
        StyledView::default(),
        AmbientLight {
            brightness: 900.0,
            ..default()
        },
        Transform::default(),
    ));
    if pictures {
        let [width, height] = size().map(|n| n as u32);
        let mut image =
            Image::new_target_texture(width, height, TextureFormat::Rgba8UnormSrgb, None);
        image.texture_descriptor.usage |= TextureUsages::COPY_SRC;
        let image = images.add(image);
        camera.insert((
            RenderTarget::Image(image.clone().into()),
            // The words on the screen are in the picture.
            IsDefaultUiCamera,
        ));
        let camera = camera.id();
        commands.insert_resource(Picture(image));
        return camera;
    }
    camera.id()
}
