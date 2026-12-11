import { cn } from "@/lib/utils";
import { Button, Icons, Separator, buttonVariants } from "@wealthfolio/ui";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation } from "react-router-dom";
import logo from "@/assets/logo.png";
import { type NavLink, type NavigationProps, isPathActive } from "./app-navigation";
import { resolveNavigationIcon } from "./navigation-icons";

interface AppSidebarProps {
  navigation: NavigationProps;
}

export function AppSidebar({ navigation }: AppSidebarProps) {
  const { t } = useTranslation();
  const [collapsed, setCollapsed] = useState(true);

  return (
    <div
      className={cn({
        "light:bg-secondary/50 hidden h-full pt-12 transition-[width] duration-300 ease-in-out motion-reduce:transition-none md:flex md:flex-shrink-0 md:overflow-hidden": true,
        "md:w-sidebar": !collapsed,
        "md:w-sidebar-collapsed": collapsed,
      })}
    >
      <div className="z-20 w-full rounded-xl md:flex">
        <div className="flex w-full flex-col">
          <div className="flex min-h-0 w-full flex-1 flex-col">
            <div className="scrollbar-hide min-h-0 flex-1 overflow-y-auto">
              <nav aria-label={t("common:layout.sidebar")} className="flex shrink-0 flex-col p-2">
                <div className="draggable flex items-center justify-center pb-6">
                  <Link
                    to="/"
                    aria-label={t("common:app_name")}
                    className="group/logo block shrink-0 [perspective:400px]"
                  >
                    {/* Collapsing flips the logo; hovering turns it a quarter clockwise, as on
                        the website (mirrored while collapsed, hence -90deg). */}
                    <img
                      className={cn(
                        "h-10 w-10 rounded-full bg-transparent shadow-lg transition-transform duration-1000 ease-in-out motion-reduce:transition-none",
                        collapsed
                          ? "motion-safe:[transform:rotateY(180deg)] motion-safe:group-hover/logo:[transform:rotateY(180deg)_rotate(-90deg)]"
                          : "motion-safe:[transform:rotateY(0deg)] motion-safe:group-hover/logo:[transform:rotateY(0deg)_rotate(90deg)]",
                      )}
                      aria-hidden="true"
                      src={logo}
                    />
                  </Link>

                  <span
                    className={cn(
                      "text-md text-foreground/90 ms-2 font-serif text-xl font-bold transition-opacity delay-100 duration-300 ease-in-out",
                      {
                        "sr-only opacity-0": collapsed,
                        "block opacity-100": !collapsed,
                      },
                    )}
                  >
                    Wealthfolio
                  </span>
                </div>

                {navigation?.primary?.map((item) => (
                  <NavItem key={item.title} item={item} collapsed={collapsed} />
                ))}
              </nav>
            </div>

            <div className="flex shrink-0 flex-col p-2">
              {navigation?.secondary?.map((item) => (
                <NavItem key={item.title} item={item} collapsed={collapsed} />
              ))}
              <Separator className="mt-0" />
              <div className="flex justify-end">
                <Button
                  title={t("common:layout.toggle_sidebar")}
                  variant="ghost"
                  onClick={() => setCollapsed(!collapsed)}
                  className="text-muted-foreground cursor-pointer rounded-md hover:bg-transparent [&_svg]:size-5!"
                  aria-label={
                    collapsed
                      ? t("common:layout.expand_sidebar")
                      : t("common:layout.collapse_sidebar")
                  }
                >
                  <Icons.PanelLeftOpen
                    size={18}
                    className={`h-5 w-5 transition-transform duration-500 ease-in-out ${!collapsed ? "rotate-180" : ""}`}
                    aria-label={
                      collapsed
                        ? t("common:layout.expand_sidebar")
                        : t("common:layout.collapse_sidebar")
                    }
                  />
                </Button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

interface NavItemProps {
  item: NavLink;
  collapsed: boolean;
  className?: string;
  onClick?: () => void;
}

function NavItem({ item, collapsed, className, ...props }: NavItemProps) {
  const location = useLocation();
  const isActive = isPathActive(location.pathname, item.href);

  return (
    <Link
      key={item.title}
      to={item.href}
      title={item.title}
      aria-current={isActive ? "page" : undefined}
      {...props}
      className={cn(
        buttonVariants({ variant: isActive ? "secondary" : "ghost" }),
        cn(
          "text-foreground [&_svg]:size-5! mb-1 h-12 rounded-md transition-all duration-300 motion-reduce:transition-colors",
          // The selected item is a flat fill, not a raised button.
          isActive && "bg-secondary hover:bg-secondary/80 border-transparent bg-none shadow-none",
          collapsed ? "justify-center" : "justify-start",
          className,
        ),
      )}
    >
      <span aria-hidden="true">{resolveNavigationIcon(item.icon, "h-5 w-5")}</span>

      <span
        className={cn({
          "ms-2 transition-opacity delay-100 duration-300 ease-in-out": true,
          "sr-only opacity-0": collapsed,
          "block opacity-100": !collapsed,
        })}
      >
        {item.title}
      </span>
    </Link>
  );
}
