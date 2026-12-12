// @vitest-environment jsdom

import { DataTable } from "@wealthfolio/ui/components/ui/data-table";
import { ResponsiveSelect } from "@wealthfolio/ui/components/ui/responsive-select";
import { createInstance } from "i18next";
import { act, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { I18nextProvider } from "react-i18next";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const i18n = createInstance();
await i18n.init({
  lng: "en",
  resources: { en: { translation: {} } },
  react: { useSuspense: false },
});

let container: HTMLDivElement;
let root: Root;

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  vi.stubGlobal(
    "matchMedia",
    vi.fn(() => ({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  localStorage.clear();
  vi.unstubAllGlobals();
});

function useMobileViewportForTest() {
  const [mobile] = useState(true);
  return mobile;
}

it("keeps the responsive selector usable when its display mode changes", () => {
  const render = (displayMode: "auto" | "desktop") =>
    act(() =>
      root.render(
        <I18nextProvider i18n={i18n}>
          <ResponsiveSelect
            options={[{ value: "cash", label: "Cash" }]}
            value="cash"
            displayMode={displayMode}
            useIsMobile={useMobileViewportForTest}
          />
        </I18nextProvider>,
      ),
    );

  render("auto");
  expect(container.querySelector('[role="combobox"]')?.getAttribute("aria-haspopup")).toBe(
    "dialog",
  );
  render("desktop");
  expect(container.querySelector('[role="combobox"]')?.getAttribute("aria-haspopup")).toBe(
    "listbox",
  );
  render("auto");
  expect(container.querySelector('[role="combobox"]')?.textContent).toContain("Cash");
});

it("restores isolated table preferences when switching between local and stored modes", () => {
  localStorage.setItem("demo:sorting", '[{"id":"label","desc":true}]');
  const columns = [{ accessorKey: "label", header: "Label" }];
  const data = [{ label: "A" }, { label: "Z" }];
  const render = (storageKey?: string) =>
    act(() =>
      root.render(
        <I18nextProvider i18n={i18n}>
          <DataTable columns={columns} data={data} storageKey={storageKey} />
        </I18nextProvider>,
      ),
    );
  const order = () => [...container.querySelectorAll("tbody td")].map((cell) => cell.textContent);

  render();
  expect(order()).toEqual(["A", "Z"]);
  render("demo");
  expect(order()).toEqual(["Z", "A"]);
  render("different");
  expect(order()).toEqual(["A", "Z"]);
  render();
  expect(order()).toEqual(["A", "Z"]);
  expect(localStorage.length).toBe(1);
});
