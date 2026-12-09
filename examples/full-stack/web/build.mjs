// Copies src/ to dist/ and stamps the version into index.html.
import { cpSync, readFileSync, writeFileSync } from "node:fs";

cpSync("src", "dist", { recursive: true });
const html = readFileSync("dist/index.html", "utf8");
writeFileSync("dist/index.html", html.replace("__VERSION__", process.env.APP_VERSION ?? "dev"));
