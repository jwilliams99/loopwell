import ts from "typescript-eslint";
export default [
  { ignores: ["node_modules/**"] },
  ...ts.configs.recommended,
  {
    rules: {
      complexity: ["error", 10],
      "max-params": ["error", 5],
      "max-lines": ["error", 1000],
      "max-statements": ["error", 50],
    },
  },
];
