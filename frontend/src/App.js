
import "@/App.css";
import React from "react";
import {
  BrowserRouter,
  Navigate,
  useLocation,
} from "react-router-dom";
import { Toaster } from "sonner";

import Estimator from "@/pages/Estimator";
import CivilScope from "@/pages/CivilScope";
import InfraExternal from "@/pages/InfraExternal";
import UtilitiesProcess from "@/pages/UtilitiesProcess";
import ReportsExport from "@/pages/ReportsExport";
import CompareOptions from "@/pages/CompareOptions";
import MyEstimates from "@/pages/MyEstimates";
import RateDatabase from "@/pages/RateDatabase";

function AppRoutes() {
  const location = useLocation();
  const pathname = location.pathname;

  const isEstimatorRoute =
    pathname === "/estimator" ||
    pathname === "/dashboard";

  // Mount the Estimator only after it is first visited.
  // Once mounted, keep it alive while navigating other pages.
  const [hasVisitedEstimator, setHasVisitedEstimator] =
    React.useState(isEstimatorRoute);

  React.useEffect(() => {
    if (isEstimatorRoute) {
      setHasVisitedEstimator(true);
    }
  }, [isEstimatorRoute]);

  const knownPaths = [
    "/",
    "/estimator",
    "/dashboard",
    "/civil-scope",
    "/infra-external",
    "/utilities-process",
    "/reports",
    "/compare",
    "/saved-estimates",
    "/rates",
  ];

  if (!knownPaths.includes(pathname)) {
    return <Navigate to="/estimator" replace />;
  }

  return (
    <>
      {/* Keep Estimator mounted when visiting other pages */}
      {hasVisitedEstimator && (
        <div className={isEstimatorRoute ? "block" : "hidden"}>
          <Estimator
            initialView={
              pathname === "/dashboard"
                ? "dashboard"
                : "new-estimate"
            }
          />
        </div>
      )}

      {/* Other application pages */}
      {pathname === "/civil-scope" && <CivilScope />}

      {pathname === "/infra-external" && <InfraExternal />}

      {pathname === "/utilities-process" && <UtilitiesProcess />}

      {pathname === "/reports" && <ReportsExport />}

      {pathname === "/compare" && <CompareOptions />}

      {pathname === "/saved-estimates" && <MyEstimates />}
      {pathname === "/rates" && <RateDatabase />}

      {pathname === "/" && (
        <Navigate to="/estimator" replace />
      )}
    </>
  );
}

function App() {
  return (
    <div className="App">
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>

      <Toaster
        position="top-right"
        richColors
      />
    </div>
  );
}

export default App;

