// Prepares the campus models of the DAI Quantum «Campus» view from the GLB files of the Torre de Control viewer («Sedes 3D»).
//
// What it does: keeps only the layers the view draws, drops the ground texture, and replaces every node's `extras` with a short allow list
// (the source files carry internal review notes that must not be published: this repository and GitHub Pages are public).
//
// One-off tool: its packages are not project dependencies. From a scratch folder:
//   npm i @gltf-transform/core@4 @gltf-transform/extensions@4 @gltf-transform/functions@4 meshoptimizer
//   node <repo>/frontend/scripts/campus/preparar-modelos.mjs <source folder with antofagasta.glb and coquimbo.glb> <repo>/frontend/public/campus
import { createRequire } from "node:module";
import { readFileSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [origen, destino] = process.argv.slice(2);
if (!origen || !destino) {
  console.error("Usage: node preparar-modelos.mjs <source folder> <destination folder>");
  process.exit(2);
}
// Packages are resolved from the current folder, not from the repository.
const require = createRequire(pathToFileURL(join(process.cwd(), "x.js")));
const traer = async (id) => import(pathToFileURL(require.resolve(id)).href);
const { NodeIO } = await traer("@gltf-transform/core");
const { EXTMeshoptCompression, KHRMeshQuantization } = await traer("@gltf-transform/extensions");
const { prune, meshopt } = await traer("@gltf-transform/functions");
const { MeshoptDecoder, MeshoptEncoder } = await traer("meshoptimizer");
await Promise.all([MeshoptDecoder.ready, MeshoptEncoder.ready]);

const CAPAS = new Set(["terreno", "placa", "limite", "contexto", "vias", "mar", "vegetacion", "edificio", "detalle"]);
const CAMPOS = ["layer", "osm", "label"];
const CREDITO = "OpenStreetMap (ODbL); terreno Copernicus DEM GLO-30; alturas Google Open Buildings 2.5D 2023 y 3D-GloBFP 2020 (CC BY 4.0); modelo DAI UCN";

/** GLB -> JSON document plus its binary chunk, without the ground texture: it is an external image that is not published. */
function sinTexturas(glb) {
  const largo = glb.readUInt32LE(12);
  const json = JSON.parse(glb.subarray(20, 20 + largo).toString("utf8"));
  const inicio = 20 + largo;
  for (const clave of ["images", "textures", "samplers"]) delete json[clave];
  for (const m of json.materials ?? []) {
    delete m.pbrMetallicRoughness?.baseColorTexture;
    delete m.pbrMetallicRoughness?.metallicRoughnessTexture;
    for (const clave of ["normalTexture", "occlusionTexture", "emissiveTexture"]) delete m[clave];
  }
  return { json, resources: { "@glb.bin": new Uint8Array(glb.subarray(inicio + 8, inicio + 8 + glb.readUInt32LE(inicio))) } };
}

const io = new NodeIO().registerExtensions([EXTMeshoptCompression, KHRMeshQuantization])
  .registerDependencies({ "meshopt.decoder": MeshoptDecoder, "meshopt.encoder": MeshoptEncoder });

for (const sede of ["antofagasta", "coquimbo"]) {
  const doc = await io.readJSON(sinTexturas(readFileSync(join(origen, `${sede}.glb`))));
  const raiz = doc.getRoot();
  for (const nodo of raiz.listNodes()) {
    const e = nodo.getExtras();
    if (!CAPAS.has(e.layer)) { nodo.dispose(); continue; }
    nodo.setExtras(Object.fromEntries(CAMPOS.filter((k) => e[k] !== undefined && e[k] !== null).map((k) => [k, e[k]])));
  }
  for (const x of [...raiz.listMeshes(), ...raiz.listMaterials(), ...raiz.listScenes(), ...raiz.listAccessors()]) x.setExtras({});
  raiz.listMeshes().forEach((m) => m.listPrimitives().forEach((p) => p.setExtras({})));
  raiz.setExtras({});
  raiz.getAsset().extras = { campus: sede, source: CREDITO };
  await doc.transform(prune(), meshopt({ encoder: MeshoptEncoder, level: "high" }));
  const salida = resolve(destino, `${sede}.glb`);
  await io.write(salida, doc);
  console.log(`${sede}: ${raiz.listNodes().length} nodes, ${(statSync(salida).size / 1e6).toFixed(2)} MB`);
}
