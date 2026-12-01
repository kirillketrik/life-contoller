import fs from "node:fs";
import path from "node:path";

const standaloneModules = path.resolve(".next/standalone/node_modules");
const installedModules = path.resolve("node_modules");
let hydrated = 0;

function walk(directory) {
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const linkPath = path.join(directory, entry.name);
    if (entry.isSymbolicLink()) {
      const targetPath = path.resolve(directory, fs.readlinkSync(linkPath));
      const relativeTarget = path.relative(standaloneModules, targetPath);
      if (relativeTarget.startsWith("..") || path.isAbsolute(relativeTarget)) continue;

      const sourcePath = path.resolve(installedModules, relativeTarget);
      if (!fs.existsSync(sourcePath)) continue;

      if (!fs.existsSync(targetPath)) {
        fs.mkdirSync(path.dirname(targetPath), { recursive: true });
        fs.cpSync(sourcePath, targetPath, {
          recursive: true,
          dereference: true,
          force: true,
        });
        hydrated += 1;
      } else if (relativeTarget.includes(`${path.sep}@swc${path.sep}helpers`)) {
        const sourceEsm = path.join(sourcePath, "esm");
        const targetEsm = path.join(targetPath, "esm");
        if (fs.existsSync(sourceEsm) && !fs.existsSync(targetEsm)) {
          fs.cpSync(sourceEsm, targetEsm, {
            recursive: true,
            dereference: true,
            force: true,
          });
          hydrated += 1;
        }
      }
    } else if (entry.isDirectory()) {
      walk(linkPath);
    }
  }
}

walk(standaloneModules);
console.log(`Hydrated ${hydrated} pnpm runtime links in Next.js standalone output.`);
