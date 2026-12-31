/// <reference types="vite/client" />
declare module "hdbscan-wasm/hdbscan_wasm_bg.js" {
  export { hdbscan } from "hdbscan-wasm";
  export function __wbg_set_wasm(value: WebAssembly.Exports): void;
  export function __wbindgen_init_externref_table(): void;
}
