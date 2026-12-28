# Corbel integration

The workbench now uses React, TypeScript, Tailwind CSS and shadcn-compatible local UI components. Python continues to handle validation, investigation jobs and evidence exports.

## Component and attribution

The complete free [Corbel — Sales Analytics Dashboard by Code and Chill](https://21st.dev/@codeandchill/components/corbel-sales-dashboard) was retrieved from 21st and copied into `components/ui/corbel-sales-dashboard.tsx`. Its author header and link remain intact. The pasted request contained only the beginning of the component; the full published source was used.

`components/ui/corbel-workspace.tsx` adapts the layout for execution-data investigations and reuses the actual `PillTabs` and `RiseTitle` implementations exported from the original component. `components/ui/corbel-theme.css` contains the component's extracted theme CSS so the application does not need an inline style block. The original retail dashboard is preserved as a reference implementation but is not mounted in the investigation workflow. No sales figures, fabricated users, retail notifications or locked pages appear as investigation data.

All displayed run metrics come from the local engine, except clearly identified configuration counts. The gauge represents tested/eligible indirect accounts, never fraud confidence. The method chart counts exploratory findings; overlapping evidence is not presented as manipulated volume.

## Project structure

```text
components/ui/                 Shared shadcn-style UI and the complete Corbel source
components/ui/corbel-workspace.tsx  Investigation shell
src/App.tsx                    Data, methods, case review and exports
src/hooks/use-workbench.ts     Typed local API state and polling
src/types.ts                   API contracts
src/index.css                  Tailwind entry and workbench styles
lib/utils.ts                   cn(): clsx + tailwind-merge
components.json                shadcn paths and style configuration
vite.config.ts                 React, Tailwind, @ alias and local API proxy
surveillance/                  Existing Python investigation engine and server
frontend-dist/                 Production frontend, generated and ignored by Git
```

`@/` resolves to the repository root. The default UI directory is **`/components/ui`**, as requested. Keeping this path consistent with `components.json` allows shadcn additions and registry imports to resolve without moving files or changing generated imports. Styles default to **`src/index.css`**. Tailwind scans only `src/` and `components/`, not trade datasets or generated analysis files.

## Install and run

Node must satisfy the installed Vite version's engines (currently `^20.19.0 || >=22.12.0`). The lockfile pins resolved dependencies.

```powershell
npm ci
npm run build
python -m pip install -r requirements-analysis.txt
python -m surveillance.server --port 8766
```

Open `http://127.0.0.1:8766`. The Python server serves the built React app and API from the same loopback origin. Fonts, icons and scripts are bundled locally. No CDN is required at runtime. If the build does not exist, the previous lightweight frontend remains a fallback; build first to use Corbel.

For frontend development, run the Python server on port 8766, then `npm run dev` in another terminal. Vite proxies the API, sample CSV and case study to that server. Its trusted local proxy strips the browser Origin header before forwarding; production keeps same-origin checks and session tokens.

## shadcn / Tailwind / TypeScript setup

The setup is already complete. In a fresh project, the equivalent starting point is:

```powershell
npm create vite@latest my-workbench -- --template react-ts
cd my-workbench
npm install
npm install tailwindcss @tailwindcss/vite
# Configure the Tailwind Vite plugin and TypeScript @ alias first.
npx shadcn@latest init
npx shadcn@latest add button card input
npm install motion lucide-react @fontsource/urbanist
```

For this repository, use the existing `components.json`, alias and local components rather than running `init` over them. Additional components can be added with `npx shadcn@latest add <component>`; inspect any proposed changes before replacing the adapted UI files.

Setup references: [shadcn Vite installation](https://ui.shadcn.com/docs/installation/vite), [Tailwind's Vite integration](https://tailwindcss.com/docs/installation/using-vite).

## Checks

```powershell
npm run build
python scripts/check_workbench.py
python -m unittest discover -s tests -v
```

The browser check covers the rendered Corbel shell, a real CSV upload with renamed columns, parameter changes, source previews, maps, downloadable evidence, 320/375px layouts, escaped uploaded IDs and no external runtime requests. These checks validate the integration, not misconduct classification.
