import {readFileSync} from "node:fs";

// Relative asset URLs work at the root or inside a GitHub Pages subfolder.
export default {
  base: "./",
  plugins: [{
    name: "arena-notices",
    apply: "build",
    generateBundle() {
      const packages = [
        "react", "react-dom", "react-chessboard", "chess.js", "@fontsource-variable/inter",
        "lucide-react", "scheduler", "@dnd-kit/core", "@dnd-kit/accessibility",
        "@dnd-kit/utilities", "tslib",
      ];
      const notices = packages.map(name => {
        const license = name === "tslib" ? "LICENSE.txt" : "LICENSE";
        return name + "\n\n" + readFileSync("node_modules/" + name + "/" + license, "utf8");
      });
      this.emitFile({type:"asset", fileName:"NOTICES.txt", source:notices.join("\n\n")});
      this.emitFile({type:"asset", fileName:"LICENSE", source:readFileSync("LICENSE")});
      this.emitFile({type:"asset", fileName:".nojekyll", source:""});
    },
  }],
};
