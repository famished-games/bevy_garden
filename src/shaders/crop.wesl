// The plants of the garden, painted as the grass and the trees of the terrain are: flat tones
// with crisp borders, teal in the shade, warm in the light. What a vertex carries: see
// `Painter` in models.rs.

import bevy_anime_terrain::shaders::common::{Light, Style, apply_haze, clouded, cloud_shadow, grazing_light, hash, leaf_color, shaded, snowed, sun, through_leaf, wind_wave};
import bevy_pbr::render::mesh_functions;
import bevy_pbr::render::view_transformations::position_world_to_clip;
@if(!PREPASS_PIPELINE)
import bevy_pbr::render::mesh_view_bindings::globals;
@if(PREPASS_PIPELINE)
import bevy_render::globals::Globals;
@if(MOTION_VECTOR_PREPASS)
import bevy_pbr::render::mesh_view_bindings::view;
@if(MOTION_VECTOR_PREPASS)
import bevy_pbr::prepass::bindings::previous_view_uniforms;

// The time is there in the prepass too, but elsewhere.
@if(PREPASS_PIPELINE)
@group(0) @binding(1) var<uniform> globals: Globals;

@group(constants::MATERIAL_BIND_GROUP) @binding(0) var<uniform> style: Style;

// What a face is. Same numbers as `Surface` in models.rs. Green ones are 2 and more.
const SOLID: u32 = 0u;
const PETAL: u32 = 1u;
const LEAF: u32 = 2u;
const STEM: u32 = 3u;

struct Vertex {
    @builtin(instance_index) instance: u32,
    @location(0) position: vec3<f32>,
    // That of the whole plant there, rather than of the face.
    @location(1) normal: vec3<f32>,
    // Of what is green, how far from the first green of the grass to the second, then to its
    // shade. Then the tone.
    @location(2) color: vec4<f32>,
    // What it is; how far along the stroke, from 0 at its foot; how much the wind moves it;
    // how far from a point of the plant its own shadow ends.
    @location(3) look: vec4<f32>,
}

struct Varyings {
    // The depth prepass must find exactly the same depth.
    @builtin(position) @invariant clip: vec4<f32>,
    @location(0) world_position: vec3<f32>,
    @location(1) normal: vec3<f32>,
    @location(2) color: vec4<f32>,
    // How far along the stroke.
    @location(3) along: f32,
    @location(4) @interpolate(flat) kind: u32,
    // Random, wind wave, how far its own shadow ends, light left by the clouds.
    @location(5) @interpolate(flat) plant: vec4<f32>,
}

// Bent by the same waves of wind as the grass: see `swayed` in plant_field.wesl.
fn swayed(root: vec3<f32>, still: vec3<f32>, response: f32, luck: f32, wave: f32) -> vec3<f32> {
    let up = max(still.y, 0.0);
    let phase = luck * 6.283 + dot(root.xz, vec2<f32>(1.7, 1.1));
    let pace = 4.6 + 2.8 * fract(luck * 13.7);
    let flutter = sin(globals.time * pace + phase) * style.wind_detail.y * (0.6 + 0.8 * wave);
    let aside = sin(globals.time * pace * 0.43 + phase * 1.7) * style.wind_detail.y * (0.4 + wave);
    let push = wave * style.wind.z * (1.0 + style.cover.z * 2.6 * smoothstep(0.55, 1.0, wave));
    let bend = (push + flutter) * response * up * up;
    let wind = style.wind.xy;
    let lean = wind * bend + vec2<f32>(-wind.y, wind.x) * aside * response * up * up;
    var offset = still;
    offset.x += lean.x;
    offset.z += lean.y;
    offset.y -= min(dot(lean, lean) / max(up, 0.05) * 0.5, up * 0.8);
    return offset;
}

// For the picture, the depth prepass and the shadows alike.
@vertex
fn vertex(in: Vertex) -> Varyings {
    var out: Varyings;
    let world_from_local = mesh_functions::get_world_from_local(in.instance);
    let root = world_from_local[3].xyz;
    // What flies, once picked, must not change colour on its way.
    let luck = select(0.5, hash(root.xz * 7.3), in.look.z > 0.0);
    let wave = wind_wave(style, root.xz, globals.time, 0.0);
    out.kind = u32(round(in.look.x));
    out.color = in.color;
    if (out.kind >= LEAF) {
        let grass = mix(style.grass_a.rgb, style.grass_b.rgb, in.color.r);
        out.color = vec4<f32>(mix(grass, style.grass_shadow.rgb, in.color.g), in.color.a);
    }
    out.along = in.look.y;
    let size = length(world_from_local[1].xyz);
    out.plant = vec4<f32>(luck, wave, in.look.w * size, cloud_shadow(style, root.xz, globals.time));
    out.normal = mesh_functions::mesh_normal_local_to_world(in.normal, in.instance);

    let still = (world_from_local * vec4<f32>(in.position, 1.0)).xyz - root;
    out.world_position = root + swayed(root, still, in.look.z, luck, wave);
    if (out.kind == LEAF && in.look.z > 0.0) {
        // Leaves nod too, the more so towards their tip, each part of the plant in its time, and
        // each plant at its pace. Not at that of the wind: once multiplied by the time, its least
        // change would shake them.
        let beat = globals.time * (2.1 + 1.5 * fract(luck * 7.7)) + dot(still, vec3<f32>(9.0, 6.0, 8.0)) + luck * 6.283;
        out.world_position.y += sin(beat) * in.look.y * in.look.y
            * (0.004 + 0.05 * max(still.y, 0.0)) * (0.25 + 0.75 * wave);
    }
    out.clip = position_world_to_clip(out.world_position);
    return out;
}

// Fruit, petals and wood: the softer shade of the flowers of the meadow, in flat tones too.
fn solid_color(light: Light, own: vec3<f32>, tone: f32, normal: vec3<f32>, lit: f32) -> vec3<f32> {
    let v = dot(normal, light.direction) * 0.5 + 0.5 + (tone - 0.5) * 0.6;
    let dark = own * vec3<f32>(0.55, 0.6, 0.75)
        * mix(0.78, 1.0, smoothstep(0.16, 0.2, v)) * mix(1.0, 1.18, smoothstep(0.56, 0.6, v));
    let middle = own * mix(vec3<f32>(0.74, 0.72, 0.78), vec3<f32>(1.0), smoothstep(0.54, 0.58, v));
    let bright = own * vec3<f32>(1.1, 1.1, 1.04) + vec3<f32>(0.05, 0.045, 0.02);
    let sunny = smoothstep(0.37, 0.41, v) * lit;
    let color = mix(shaded(style, own, dark), middle * light.tint * grazing_light(style, sunny), sunny);
    return mix(color, bright * light.tint, smoothstep(0.77, 0.81, v) * lit);
}

@if(!PREPASS_PIPELINE)
@fragment
fn fragment(in: Varyings) -> @location(0) vec4<f32> {
    let tone = in.color.a;
    // Darker at the foot of each stroke, as the grass.
    var own = in.color.rgb * mix(1.0 - style.wind_detail.w, 1.0, clamp(in.along, 0.0, 1.0));
    let normal = normalize(in.normal);
    // Out of its own shadow, but not of that of the others.
    let light = sun(normal, in.world_position, in.clip.xy, in.plant.z);
    let lit = smoothstep(0.25, 0.75, light.shadow * in.plant.w) * clouded(style);
    var color: vec3<f32>;
    if (in.kind >= LEAF) {
        // No two plants are quite of the same green.
        own *= mix(vec3<f32>(0.88, 0.93, 1.0), vec3<f32>(1.1, 1.06, 0.96), in.plant.x);
        color = leaf_color(style, light, own, tone, in.plant.x, normal, in.world_position, lit);
    } else {
        color = solid_color(light, own, tone, normal, lit);
        if (in.kind == PETAL) {
            color += through_leaf(style, light, own, in.world_position) * lit * 0.6;
        }
    }
    color *= 1.0 - in.plant.y * style.wind_detail.z * 0.3;
    color = snowed(style, light, color, normal, tone);
    return vec4<f32>(apply_haze(style, color, in.world_position), 1.0);
}

// The depth prepass and the shadows.

// Only when the camera asks for normals or motion: a struct cannot be empty.
@if(NORMAL_PREPASS || MOTION_VECTOR_PREPASS)
struct PrepassOutput {
    @if(NORMAL_PREPASS) @location(0) normal: vec4<f32>,
    @if(MOTION_VECTOR_PREPASS) @location(1) motion: vec2<f32>,
}

@if(PREPASS_PIPELINE && (NORMAL_PREPASS || MOTION_VECTOR_PREPASS))
@fragment
fn prepass_fragment(in: Varyings) -> PrepassOutput {
    var out: PrepassOutput;
    @if(NORMAL_PREPASS) {
        out.normal = vec4<f32>(normalize(in.normal) * 0.5 + 0.5, 1.0);
    }
    @if(MOTION_VECTOR_PREPASS) {
        // The motion of the camera only: the wind is left out.
        let now = view.unjittered_clip_from_world * vec4<f32>(in.world_position, 1.0);
        let before = previous_view_uniforms.unjittered_clip_from_world * vec4<f32>(in.world_position, 1.0);
        out.motion = (now.xy / now.w - before.xy / before.w) * vec2<f32>(0.5, -0.5);
    }
    return out;
}

// Only for the graphics cards which cannot do without.
@if(PREPASS_PIPELINE && !(NORMAL_PREPASS || MOTION_VECTOR_PREPASS))
@fragment
fn prepass_fragment() {}
