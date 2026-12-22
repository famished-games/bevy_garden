# Le style des plantes

Le modèle, c'est l'herbe et les arbres du terrain. Une plante du potager doit avoir l'air peinte par la même main.

**En une phrase** : de la gouache. De grandes formes plates aux bords nets, en quelques tons francs, vert sombre à l'ombre et vert doré au soleil.

![Planche de style : les formes, les tons, les tailles, et les plantes finies](images/style.jpg)

## Les règles

1. **La silhouette d'abord.** Quelques grandes formes avec des vides entre elles. On reconnaît la plante de loin, rien qu'à son contour.
2. **Rien de fin.** Une feuille fait au moins 5 cm de large, une tige 2,5 cm. Rien sous 2 cm, sauf une pointe. À 8 m, un pixel vaut 7 mm : ce qui est plus fin scintille.
3. **Des aplats.** Chaque vert n'a que six tons. Le seul dégradé : le pied d'une feuille est 22 % plus sombre que sa pointe.
4. **Une grande feuille a deux moitiés**, l'une plus claire que l'autre. C'est ce qui dessine son milieu, jamais un trait.
5. **La plante s'éclaire comme une seule masse** : un côté au soleil, un côté à l'ombre, le dessous très sombre.
6. **Surtout du vert moyen et du vert foncé.** Le vert clair reste jaune même à l'ombre : seulement pour quelques feuilles du sommet.
7. **Les couleurs vives sont pour les fruits et les fleurs**, en grosses formes. Le reste est vert ou brun.
8. **Rien de droit, rien de symétrique.** Et jamais deux plantes voisines du même vert.

## Les couleurs

Aucun vert n'est écrit en dur. Le jeu les mélange à partir du style du terrain (`Paint::of` dans `src/models.rs`, puis `crop.wesl`) : si l'herbe change de couleur, les plantes suivent. Blender utilise les mêmes mélanges, avec les verts des exemples (`examples/common/mod.rs`).

| Matière | Mélange | Où |
|---|---|---|
| `leaf_light` | 60 % vers l'herbe claire | au sommet, peu |
| `leaf` | 15 % vers l'ombre de l'herbe | partout |
| `leaf_dark` | 65 % vers l'ombre de l'herbe | dessous, dedans |
| `stem` | 30 % vers l'herbe claire | les tiges |

Le soleil bas des exemples multiplie tout ce qu'il éclaire par (1,15 ; 0,75 ; 0,44) : c'est lui qui tire les verts vers l'olive, et le blanc vers l'orangé. Pour juger une couleur, il faut la voir sous cette lumière.

## Ce qu'il faut éviter

Mesuré sur des images, entre une première version des plantes et l'herbe et les buissons, à la même distance :

| Défaut | Premières plantes | Herbe et buissons |
|---|---|---|
| Nervures claires : contraste entre tons voisins | 0,10 à 0,14 | 0,05 à 0,09 |
| Feuilles dentelées : part du feuillage plus fine que 3 pixels | carotte 82 %, tomate 44 % | herbe 11 %, buissons 2 % |
| Presque pas d'ombre : une feuille au soleil contre une feuille à l'ombre | 1,1 à 1,2 fois plus claire | 1,9 à 2,1 fois |
| Trop de triangles, pour une plante mûre | 3000 à 8900 | un arbre proche : moins de 1800 |

## Retoucher une plante dans Blender

Ouvrir `blender/crops.blend`. Les plantes y sont éclairées comme dans le jeu, à côté de l'herbe et d'un buisson (collection `reference`, jamais exportée).

- Un objet par plante : `<plante>_<stade>_<variante>`, par exemple `tomato_ripe_1`, et `tomato_produce` pour ce qu'on récolte. Garder ces noms, et ceux des matières.
- La clarté de chaque feuille se peint dans l'attribut de couleur `tone` : 0,5 est neutre, plus haut est plus clair.
- Une grande feuille a deux matières, une par moitié : par exemple `leaf` et `leaf_dark`.

Puis, pour le jeu :

```sh
blender blender/crops.blend --background --python blender/export.py
```

Le script vérifie les noms, les tailles et le nombre de triangles, puis écrit `src/models/*.glb`. Il refuse une plante mal faite, en disant pourquoi.

## Refaire une plante par son script

Chaque plante est aussi un petit script (`blender/tomato.py`…), écrit avec les pinceaux de `blender/style.py` : brin, feuille, tige, fruit. Les règles ci-dessus sont dans les pinceaux.

```sh
# Refait la tomate pour le jeu, et deux images pour la voir : essai.png et essai_close.png.
blender --background --factory-startup --python blender/make_crops.py -- tomato --render essai.png
# Refait les quatre plantes, et le fichier à ouvrir dans Blender.
blender --background --factory-startup --python blender/make_crops.py -- --blend blender/crops.blend
```

Attention : ce qui a été changé à la main dans `crops.blend` est alors perdu.

## Voir le résultat

`cargo run --release --example nursery` montre toutes les plantes, à tous les stades, dans la même lumière.
