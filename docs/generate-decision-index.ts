const root = new URL("../../", import.meta.url);
const isa = await Bun.file(new URL("ISA.md", root)).text();
const decisions = isa.split("\n## Decisions\n", 2)[1]?.split("\n## Changelog\n", 1)[0] ?? "";
const rows: string[][] = [];
for (const line of decisions.split("\n")) {
  const header = line.match(/^- \*\*(C-\d{3}[AB]?) — ([^—]+) — ([^：]+)：\*\* (.*)$/);
  if (header) rows.push(header.slice(1));
  else if (rows.length && !line.startsWith("- **")) rows.at(-1)![3] += ` ${line.trim()}`;
}
const table = rows.map(([id, date, status, text]) =>
  `| ${id} | ${date.trim()} | ${status.trim()} | ${text.replace(/[`|]/g, "").replace(/\s+/g, " ").slice(0, 100)} |`
).join("\n");
const output = `# Mis-VLN decision index

Generated from [\`ISA.md\`](../../ISA.md). This file is navigation only;
ISA remains the sole project-level source of truth. Do not edit rows manually.

Regenerate with:

\`\`\`bash
bun docs/generate-decision-index.ts
\`\`\`

| Decision | Date | Status | Subject preview |
|---|---|---|---|
${table}
`;
await Bun.write(new URL("lavira-code/docs/DECISION_INDEX.md", root), output);
