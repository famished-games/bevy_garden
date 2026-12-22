# bevy_garden

Un potager pour vos jeux [Bevy](https://bevyengine.org) 0.20, sur un terrain
[bevy_anime_terrain](https://github.com/famished-games/bevy_anime_terrain) : creuser, semer,
arroser, irriguer, voir pousser, récolter.

![un potager au bord d'une mare](docs/images/garden.jpg)

```
cargo run --release --example garden
```

Du pré à la récolte, en huit jours de jeu :

![le film : creuser, semer, arroser, dormir, récolter](docs/images/film.webp)

| Touche | Action |
|---|---|
| `1` | Pelle : un clic, un trou ; maintenir, un sillon (depuis un trou existant : un embranchement) |
| `2` | Graines (`2` à nouveau ou la molette : changer de graine) ; maintenir pour semer le long d'un sillon |
| `3` | Arrosoir (arrose dans un rayon de 55 cm) |
| `4` | Mains (récolter) |
| Clic droit | Arracher la plante, ou reboucher le trou |
| `J` | Dormir : le lendemain matin |
| `T` | Temps ×20 |

Dans l'exemple, la caméra avance avec les flèches, tourne avec le clic du milieu ou avec les
touches `A` et `E` (`Q` et `E` sur un clavier QWERTY), et zoome avec la molette.

## Les plantes

| | |
|---|---|
| ![carottes](docs/images/carrots.jpg)<br>**Carotte** : 3 jours, une plante tous les 22 cm | ![tomates](docs/images/tomatoes.jpg)<br>**Tomate** : 5 jours, tous les 50 cm ; elle redonne 2 jours après la récolte |
| ![citrouilles](docs/images/pumpkins.jpg)<br>**Citrouille** : 7 jours, tous les 85 cm | ![tournesols](docs/images/sunflowers.jpg)<br>**Tournesol** : 4 jours, tous les 35 cm ; il se tourne vers le soleil |

* **Pas de grille** : on creuse où l'on veut, sur l'herbe ou la terre (pas dans l'eau, ni sur une
  route, ni sur une pente trop raide). En maintenant le clic, la main trace un sillon dans
  n'importe quelle direction, même en courbe : un trou tous les 30 cm, reliés par une rigole. Un
  sillon qui part d'un trou, ou qui arrive sur un trou, s'y raccorde.
* **De la terre nue autour des plantes**, pour bien les voir : l'herbe disparaît à 50 cm autour
  d'un trou, et à 1 m autour de ce qu'on y sème. Elle revient telle qu'elle était quand on
  rebouche.
* **De la place** : si une plante est trop près d'une autre, le curseur passe au rouge.
* **Elles poussent par jour** : chaque matin à 6 h, une plante arrosée la veille avance d'un jour.
  La terre s'assombrit quand elle est mouillée, s'éclaircit au fil de la journée, et redevient
  sèche à l'aube. Une journée dure 6 minutes (`GardenSettings::day_length` ; `None` pour ne
  passer au jour suivant qu'en dormant).

Chaque plante a quatre stades (pousse, jeune, grande, mûre) et trois variantes. L'exemple
`nursery` les montre toutes :

```
cargo run --release --example nursery
```

![la pépinière : toutes les plantes, à tous les stades](docs/images/nursery.jpg)

## L'eau

![la mare alimente les rigoles](docs/images/water.jpg)

* **L'arrosoir** : l'eau versée continue le long des sillons, jusqu'à 2,5 m, vers les trous qui
  ne sont pas plus hauts que celui où elle tombe. Sur une pente, on arrose tout un rang par le
  haut.
* **L'eau du terrain** : un sillon creusé jusqu'à une mare amène son eau à tous les trous qui ne
  sont pas plus hauts qu'elle, aussi loin que vont les sillons. Ils restent irrigués tous les
  jours. À couper si c'est la mer : `GardenSettings::terrain_water`.
* **Une source** (un puits, une citerne, une fontaine) :
  `GardenAction::Source { at, head }` alimente les trous à moins de 50 cm. L'eau monte à `head`
  mètres au-dessus du sol, et suit les sillons jusqu'aux trous plus bas que ce niveau. Un petit
  bassin de pierres est dessiné.

On voit l'eau courir le long des sillons, à la vitesse de la marche. Versée, elle reste quelques
secondes puis s'infiltre ; irriguée, elle reste.

## Utilisation

```toml
[dependencies]
bevy = "0.20.1"
bevy_anime_terrain = { git = "https://github.com/famished-games/bevy_anime_terrain" }
bevy_garden = { git = "https://github.com/famished-games/bevy_garden" }
```

```rust
use bevy::{core_pipeline::tonemapping::Tonemapping, prelude::*};
use bevy_anime_terrain::prelude::*;
use bevy_garden::prelude::*;

fn main() {
    App::new()
        .add_plugins((DefaultPlugins, AnimeTerrainPlugin, GardenPlugin))
        .add_systems(Startup, setup)
        .run();
}

fn setup(mut commands: Commands) {
    commands.spawn((
        AnimeTerrain { height: HeightSource::Flat, ..default() },
        AnimeTerrainStyle::sunny(),
    ));
    commands.spawn((DirectionalLight { shadow_maps_enabled: true, ..default() }, StyledSun));
    // `GardenCursor` : la souris jardine à travers cette caméra.
    commands.spawn((
        Camera3d::default(),
        Tonemapping::Linear,
        StyledView::default(),
        // Éclaire l'ombre des plantes sur la terre retournée.
        AmbientLight { brightness: 900.0, ..default() },
        Transform::from_xyz(0.0, 4.0, 5.0).looking_at(Vec3::ZERO, Vec3::Y),
        GardenCursor,
    ));
}
```

Sous Linux, il faut `libfontconfig-dev` en plus des
[bibliothèques de Bevy](https://github.com/bevyengine/bevy/blob/main/docs/linux_dependencies.md).

Un jeu peut aussi jardiner lui-même, et savoir ce qui se passe :

| | |
|---|---|
| `GardenAction` | message à envoyer : `Dig { at, from }` (`from` : le trou précédent du sillon), `Sow`, `Water`, `Harvest`, `Clear`, `Source`, `Sleep` |
| `GardenEvent` | message reçu, pour les sons par exemple : `Dug`, `Sown`, `Watered`, `Flowed`, `Grew`, `Harvested`, `Pulled`, `Filled`, `NewDay` |
| `GardenSettings` | durée d'une journée, vitesse du temps, eau du terrain |
| `GardenClock` | le jour et l'heure |
| `Harvest` | ce qui a été récolté |
| `CropModels` | vos propres plantes : `app.insert_resource(CropModels("plantes".into()))`, avant `GardenPlugin`, avec les quatre mêmes fichiers dans `assets/plantes/` |

Les points sont ceux du terrain, en coordonnées locales, comme pour `TerrainData`. Toute l'API :
`cargo doc --open`.

Si votre jeu prend `bevy_anime_terrain` dans un dossier (`path = "../bevy_anime_terrain"`), dites
à Cargo que c'est le même pour le potager, dans le `Cargo.toml` du jeu :

```toml
[patch."https://github.com/famished-games/bevy_anime_terrain"]
bevy_anime_terrain = { path = "../bevy_anime_terrain" }
```

## Style

Le potager prend les couleurs du terrain (`AnimeTerrainStyle`) : sa terre est la terre du
terrain, retournée et plus sombre ; ses verts sont ceux de l'herbe ; son eau est celle des mares.

Les plantes sont des modèles faits dans Blender (`blender/crops.blend`), un fichier `.glb` par
espèce dans `src/models/`, inclus dans le programme. Elles sont peintes comme l'herbe et les
arbres : mêmes tons francs, même vent. Les règles du style, et comment retoucher ou refaire une
plante : [docs/style.md](docs/style.md).

Et pour la main : des mottes volent quand on creuse, des gouttes tombent de l'arrosoir, les
plantes rebondissent quand on les sème, qu'on les arrose ou qu'elles poussent. Ce qu'on récolte
saute de la plante avec son nombre qui s'élève (« +3 Tomates »), et des lucioles montent
au-dessus des plantes mûres.

## Modifier la crate

```
cargo test
cargo clippy --all-targets -- -D warnings
cargo fmt --check
```

Pour essayer en même temps un `bevy_anime_terrain` modifié, dans le dossier voisin :

```
cargo run --release --example garden --config "patch.'https://github.com/famished-games/bevy_anime_terrain'.bevy_anime_terrain.path='../bevy_anime_terrain'"
```

Cargo change alors `Cargo.lock` : `git checkout Cargo.lock` le remet comme avant.

Les images de cette page viennent des deux exemples, sans ouvrir de fenêtre. Les variables sont
décrites en haut de `examples/garden.rs` et de `examples/nursery.rs` :

```sh
SHOT=potager.png VIEW="-3.6 1.5 -3.6 0.2 0.8 -0.6" cargo run --release --example garden
FILM=dossier SIZE=1200x675 VIEW="-5.7 2.9 0.3 0.8 0.62 -0.45" cargo run --release --example garden
ffmpeg -framerate 20 -i dossier/%04d.png -vf scale=960:-1 -c:v libwebp_anim -quality 55 -loop 0 film.webp
```

## Licence

[MIT](LICENSE-MIT) ou [Apache-2.0](LICENSE-APACHE), au choix.
