import {cookies} from "next/headers";
import ThemeToggle from "./ThemeToggle";
import "./style.css";

export const metadata = { title: "SST Assistant", description: "Search SST academic policies and find official links." };

export default async function Layout({children}) {
  const theme = (await cookies()).get("sst_theme")?.value === "light" ? "light" : "black";
  return <html lang="en" data-theme={theme}><body>
    <ThemeToggle initialTheme={theme}/>
    {children}
  </body></html>;
}
