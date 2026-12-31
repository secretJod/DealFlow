import { useTheme } from "../../context/ThemeContext";
import Icon from "../ui/Icon";

function ThemeToggle() {
  const { resolved, toggle } = useTheme();
  const next = resolved === "dark" ? "light" : "dark";
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={`Switch to ${next} mode`}
      title={`Switch to ${next} mode`}
      className="inline-flex h-10 w-10 items-center justify-center rounded-lg text-muted hover:bg-surface-2 hover:text-fg"
    >
      <Icon name={resolved === "dark" ? "sun" : "moon"} />
    </button>
  );
}

export default ThemeToggle;
