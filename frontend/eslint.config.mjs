import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    "public/landing/**",
  ]),
  // The front page is plain JavaScript without React: a method called use() is no hook there, and `a ? b() : c()` stands as a statement.
  {
    files: ["landing/**"],
    rules: { "react-hooks/rules-of-hooks": "off", "@typescript-eslint/no-unused-expressions": "off", "@typescript-eslint/no-this-alias": "off", "import/no-anonymous-default-export": "off" },
  },
]);

export default eslintConfig;
