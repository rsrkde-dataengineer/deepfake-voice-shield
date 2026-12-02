// Run the real Apps Script (web_app/Code.gs) in Node against a local copy of the Drive folder.
// DriveApp, HtmlService, Utilities and Logger are mocked over the folder; everything else is Code.gs's own code.
//   node run_codegs.js <Code.gs> <site folder> <out.json> [page ...]
// Writes { pages: {page: served html}, audio: {name: base64 | "ERROR: ..."}, rejected: [...], setupLog: [...] }.
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const [codePath, folder, outPath, ...pages] = process.argv.slice(2);

function iter(list) { let i = 0; return { hasNext: () => i < list.length, next: () => list[i++] }; }
function file(p) {
  const st = fs.statSync(p);
  return {
    getName: () => path.basename(p), isTrashed: () => false, getLastUpdated: () => st.mtime, getSize: () => st.size,
    getBlob: () => ({ getDataAsString: () => fs.readFileSync(p, "utf8"), getBytes: () => fs.readFileSync(p) }),
  };
}
const folderObj = {
  getName: () => path.basename(folder), isTrashed: () => false, getLastUpdated: () => new Date(),
  getFiles: () => iter(fs.readdirSync(folder).filter((n) => !n.startsWith(".")).map((n) => file(path.join(folder, n)))),
  getFilesByName: (n) => iter(fs.existsSync(path.join(folder, n)) ? [file(path.join(folder, n))] : []),
};
const logs = [];
const ctx = vm.createContext({
  DriveApp: { getFoldersByName: (n) => iter(n === path.basename(folder) ? [folderObj] : []) },
  HtmlService: {
    createHtmlOutput: (html) => {
      const o = { html, setTitle: () => o, addMetaTag: () => o, getContent: () => o.html };
      return o;
    },
  },
  Utilities: { base64Encode: (bytes) => Buffer.from(bytes).toString("base64") },
  Logger: { log: (s) => logs.push(String(s)) },
  JSON,
});
vm.runInContext(fs.readFileSync(codePath, "utf8"), ctx, { filename: "Code.gs" });

const out = { pages: {}, audio: {}, rejected: [], setupLog: [] };
for (const p of pages.length ? pages : ["game"]) out.pages[p] = ctx.doGet({ parameter: { page: p } }).getContent();
for (const n of fs.readdirSync(folder)) {
  if (!/\.(mp3|m4a)$/.test(n)) continue;
  try { out.audio[n] = ctx.getAudio(n); } catch (e) { out.audio[n] = "ERROR: " + e.message; }
}
for (const bad of ["../index.html", "index.html", "Lib Clip.m4a", "x.wav"]) {
  try { ctx.getAudio(bad); } catch (e) { out.rejected.push(bad); }
}
ctx.checkSetup();
out.setupLog = logs;
fs.writeFileSync(outPath, JSON.stringify(out));
console.log(`Code.gs: served ${Object.keys(out.pages).join(", ")}; audio ${Object.keys(out.audio).length} files; ` +
  `rejected ${out.rejected.length}/4 bad names; checkSetup: ${logs[0]} | ${logs[logs.length - 1]}`);
