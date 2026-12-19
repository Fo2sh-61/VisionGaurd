import { createBrowserRouter } from "react-router";
import Login from "./screens/Login";
import Register from "./screens/Register";
import MainLayout from "./components/MainLayout";
import Dashboard from "./screens/Dashboard";
import LiveMonitoring from "./screens/LiveMonitoring";
import AlertsCenter from "./screens/AlertsCenter";
import PersonTracking from "./screens/PersonTracking";
import CameraManagement from "./screens/CameraManagement";
import Settings from "./screens/Settings";
import HelpSupport from "./screens/HelpSupport";
import SupportChat from "./screens/SupportChat";

export const router = createBrowserRouter([
  {
    path: "/",
    Component: Login,
  },
  {
    path: "/register",
    Component: Register,
  },
  {
    path: "/dashboard",
    Component: MainLayout,
    children: [
      { index: true, Component: Dashboard },
      { path: "monitoring", Component: LiveMonitoring },
      { path: "alerts", Component: AlertsCenter },
      { path: "tracking", Component: PersonTracking },
      { path: "cameras", Component: CameraManagement },
      { path: "settings", Component: Settings },
      { path: "help", Component: HelpSupport },
      { path: "chat", Component: SupportChat },
    ],
  },
]);