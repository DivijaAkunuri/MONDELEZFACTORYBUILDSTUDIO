import React from "react";
import { useNavigate, useLocation } from "react-router-dom";
import {
  LayoutDashboard,
  Plus,
  Building2,
  Zap,
  Wrench,
  GitCompareArrows,
  FileOutput,
  Database,
  FolderOpen,
} from "lucide-react";
import { TID } from "@/constants/testIds";

const items = [
  { key: "dashboard", label: "Dashboard", icon: LayoutDashboard, path: "/dashboard" },
  { key: "new-estimate", label: "New Estimate", icon: Plus, path: "/estimator" },
  { key: "civil-scope", label: "Civil Scope", icon: Building2, path: "/civil-scope" },
  { key: "utilities-process", label: "Utilities & Process", icon: Zap, path: "/utilities-process" },
  { key: "infra-external", label: "External & Site Development", icon: Wrench, path: "/infra-external" },
  { key: "compare", label: "Compare Options", icon: GitCompareArrows, path: "/compare" },
  { key: "reports", label: "Reports & Export", icon: FileOutput, path: "/reports" },
  { key: "rates", label: "Rate Database", icon: Database, path: "/rates" },
  { key: "saved-estimates", label: "Saved Estimates", icon: FolderOpen, path: "/saved-estimates" },
];

export default function Sidebar({
  activeProject,
  result,
  inputs,
  liveRateIndex,
  reportsResult,
  reportsInputs,
  onReports,
  onDashboard,
  onNewEstimate,
}) {
  const navigate = useNavigate();
  const location = useLocation();

  const currency = "USD";

  // Match the built-up-area calculation used by Wizard.validateAreas().
  const isWarehouse = inputs?.product_category === "Warehouse";
  const warehouseType = inputs?.fg_warehouse_type || "";
  const components = Array.isArray(inputs?.building_components)
    ? inputs.building_components
    : [];

  const mainBuildingArea = !isWarehouse
    ? Number(inputs?.length_m || 0) *
    Number(inputs?.width_m || 0) *
    Math.max(1, Number(inputs?.num_floors) || 1)
    : 0;

  const rmWarehouseArea =
    !isWarehouse && components.includes("RM Warehouse")
      ? Number(inputs?.rm_wh_length_m || 0) *
      Number(inputs?.rm_wh_width_m || 0) *
      Math.max(1, Number(inputs?.rm_wh_num_floors) || 1)
      : 0;

  const chocolateFGArea =
    warehouseType === "Chocolate" || warehouseType === "Combo"
      ? Number(inputs?.fg_wh_chocolate_length_m || 0) *
      Number(inputs?.fg_wh_chocolate_width_m || 0)
      : 0;

  const bakeryFGArea =
    warehouseType === "Bakery" || warehouseType === "Combo"
      ? Number(inputs?.fg_wh_bakery_length_m || 0) *
      Number(inputs?.fg_wh_bakery_width_m || 0)
      : 0;

  const totalBuiltUpArea =
    mainBuildingArea + rmWarehouseArea + chocolateFGArea + bakeryFGArea;

  const active =
    items.find((item) => location.pathname === item.path)?.key ||
    (location.pathname.startsWith("/dashboard")
      ? "dashboard"
      : location.pathname.startsWith("/estimator")
        ? "new-estimate"
        : location.pathname.startsWith("/compare")
          ? "compare"
          : location.pathname.startsWith("/reports")
            ? "reports"
            : location.pathname.startsWith("/civil-scope")
              ? "civil-scope"
              : location.pathname.startsWith("/utilities-process")
                ? "utilities-process"
                : location.pathname.startsWith("/infra-external")
                  ? "infra-external"
                  : location.pathname.startsWith("/rates")
                    ? "rates"
                    : location.pathname.startsWith("/saved-estimates")
                      ? "saved-estimates"
                      : "");

  const idx = liveRateIndex || {};
  const idxPct = Number(idx.delta_pct || 0);

  const idxColor =
    idxPct > 0
      ? "text-amber-400"
      : idxPct < 0
        ? "text-emerald-400"
        : "text-slate-300";

  const handleNavigation = (key) => {
    if (key === "new-estimate") {
      if (onNewEstimate) {
        onNewEstimate();
      } else {
        navigate("/estimator");
      }
      return;
    }

    if (key === "dashboard") {
      if (onDashboard) {
        onDashboard();
      } else {
        navigate("/dashboard", {
          state: { result, inputs, currency },
        });
      }
      return;
    }

    if (key === "reports") {
      if (onReports) {
        onReports();
      } else {
        navigate("/reports", {
          state: {
            result: reportsResult ?? result ?? null,
            inputs: reportsInputs ?? inputs ?? {},
            currency,
          },
        });
      }
      return;
    }

    const item = items.find((entry) => entry.key === key);
    if (!item?.path) return;

    navigate(item.path, {
      state: { result, inputs, currency },
    });
  };

  return (
    <aside
      data-testid={TID.sidebar}
      className="sidebar-scroll w-[260px] flex-shrink-0 flex flex-col h-full bg-[#0B1120] text-slate-300 overflow-y-auto"
    >
      {/* Logo and application name */}
      <div className="flex-shrink-0 bg-[#0B1120]">

        {/* Gradient only behind logo and company name */}
        <div className="w-[calc(100%+12px)] -mr-3 px-5 pt-5 pb-4
                  flex items-center gap-4
                  bg-gradient-to-br from-white via-indigo-100 to-blue-200">

          <div className="w-10 h-10 flex items-center justify-center flex-shrink-0">
            <img
              src="/factory-logo.png"
              alt="Factory Logo"
              className="w-10 h-10 object-contain"
            />
          </div>

          <div className="min-w-0">
            <div className="text-slate-900 font-extrabold text-[15px]
                      leading-tight tracking-tight font-['Manrope']">
              MONDELEZ FACTORY
              <br />
              BUILD STUDIO
            </div>
          </div>

        </div>

        {/* Subtitle stays on dark background */}
        <div className="px-5 pt-2 pb-4 text-[11px] text-slate-400">
          Civil | Utilities | Infra | Food Industry
        </div>

        <div className="border-b border-slate-800/60" />

      </div>

      {/* Navigation */}
      <nav className="flex-1 py-3">
        {items.map(({ key, label, icon: Icon }) => {
          const isActive = active === key;

          return (
            <button
              key={key}
              type="button"
              data-testid={TID.navItem(key)}
              onClick={() => handleNavigation(key)}
              className={`w-full flex items-center gap-3 px-5 py-2.5 text-sm font-medium ${isActive
                ? "bg-blue-600 text-white"
                : "text-slate-400 hover:bg-slate-800/50 hover:text-slate-100"
                }`}
            >
              <Icon className="w-4 h-4 flex-shrink-0" />
              <span>{label}</span>
            </button>
          );
        })}
      </nav>

      {/* Active Project Card */}
      <div className="mx-3 mb-3 p-3 flex-shrink-0 rounded-md bg-slate-900/70 border border-slate-800 text-[12px] leading-snug">
        <div className="text-slate-500 font-semibold uppercase tracking-wider text-[10px] mb-1">
          Active Project
        </div>

        <div className="text-white font-semibold mb-2">
          {activeProject?.name ?? inputs?.project_name ?? "—"}
        </div>

        <Row
          label="Location"
          value={
            activeProject?.location ||
            [inputs?.location_city, inputs?.location_country]
              .filter(Boolean)
              .join(", ") ||
            "—"
          }
        />

        <Row
          label="Built-up Area (m²)"
          value={
            totalBuiltUpArea > 0
              ? `${totalBuiltUpArea.toLocaleString("en-IN")} m²`
              : activeProject?.builtUp ?? "—"
          }
        />

        <Row label="Version" value="1.0" />
        <Row label="Last Saved" value={activeProject?.lastSaved ?? "—"} />
      </div>

      {/* Units and Currency Card */}
      <div className="mx-3 mb-3 p-2 flex-shrink-0 rounded-md bg-slate-900/70 border border-slate-800 text-[10px]">
        <Row label="Units" value="All dimensions in metres (m)" />
        <Row label="Currency" value="USD ($)" />

        <div className="text-[10px] text-slate-500 mt-1">
          ({new Date().toLocaleDateString("en-GB")})
        </div>

        {/* Live Rate Index */}
        {idx.material_index != null && (
          <div className="mt-2 pt-2 border-t border-slate-800">
            <div className="text-slate-500 font-semibold uppercase tracking-wider text-[10px] mb-1">
              Live Rate Index
            </div>

            <div className="flex justify-between items-baseline">
              <span className="text-slate-400 text-[11px]">
                Material Index
              </span>

              <span className={`font-bold ${idxColor}`}>
                {Number(idx.material_index).toFixed(3)} (
                {idxPct >= 0 ? "+" : ""}
                {idxPct}%)
              </span>
            </div>

            <div className="text-[9px] text-slate-500 mt-0.5">
              {idx.source === "fallback"
                ? "Fallback (baseline)"
                : `Live · ${idx.commodity ?? "commodity"} ${idx.price ?? ""} ${idx.price_unit ?? ""}`}
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}

function Row({ label, value }) {
  return (
    <div className="flex justify-between gap-2 py-0.5">
      <span className="text-slate-500">{label}</span>
      <span className="text-slate-200 text-right truncate max-w-[140px]">
        {value ?? "—"}
      </span>
    </div>
  );
}