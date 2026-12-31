import { UMAP } from "umap-js";
import init from "hdbscan-wasm/hdbscan_wasm_bg.wasm?init";
import * as binding from "hdbscan-wasm/hdbscan_wasm_bg.js";

async function layout(neighbors: number[][], distances: number[][]) {
  const n = neighbors.length;
  let seed = 1701;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  let xy: number[][];
  if (n < 4) {
    xy = neighbors.map((_, i) => [
      Math.cos((i * 2 * Math.PI) / n),
      Math.sin((i * 2 * Math.PI) / n),
    ]);
  } else {
    const k = Math.min(n - 1, neighbors[0].length);
    const model = new UMAP({
      nNeighbors: k,
      nEpochs: 180,
      minDist: 0.05,
      random,
    });
    model.setPrecomputedKNN(
      neighbors.map((r) => r.slice(0, k)),
      distances.map((r) => r.slice(0, k)),
    );
    // With a supplied KNN graph the input array supplies only the sample count.
    const epochs = model.initializeFit(neighbors.map((_, i) => [i]));
    for (let i = 0; i < epochs; i++) {
      model.step();
      if (i % 10 === 0)
        self.postMessage({ progress: Math.round((i / epochs) * 100) });
    }
    xy = model.getEmbedding();
  }
  const xs = Float64Array.from(xy, (p) => p[0]),
    ys = Float64Array.from(xy, (p) => p[1]);
  let labels = new Int32Array(n).fill(-1);
  if (n >= 12) {
    self.postMessage({ progress: 100 });
    // Vite loads wasm-bindgen's binary as a same-origin worker asset.
    const wasm = await init({
      "./hdbscan_wasm_bg.js": {
        __wbindgen_init_externref_table:
          binding.__wbindgen_init_externref_table,
      },
    });
    binding.__wbg_set_wasm(wasm.exports);
    (wasm.exports.__wbindgen_start as () => void)();
    labels.set(
      binding.hdbscan(xs, ys, Math.max(5, Math.round(Math.sqrt(n) * 0.39)), 5),
    );
  }
  const left = Math.min(...xs),
    top = Math.min(...ys),
    w = Math.max(...xs) - left,
    h = Math.max(...ys) - top;
  const scale = Math.max(w, h, 1e-6);
  return xy.map(([x, y], i) => ({
    x: (x - left - w / 2) / scale,
    y: (y - top - h / 2) / scale,
    cluster: labels[i],
  }));
}
self.onmessage = async ({ data }) => {
  try {
    self.postMessage({ points: await layout(data.neighbors, data.distances) });
  } catch (e) {
    self.postMessage({ error: String(e) });
  }
};
