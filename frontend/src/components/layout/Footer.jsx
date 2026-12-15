import { Link } from "react-router-dom";
import { Logo } from "./Navbar";

function Footer() {
  return (
    <footer className="mt-16 border-t border-border bg-surface">
      <div className="mx-auto grid max-w-7xl gap-8 px-4 py-10 sm:px-6 md:grid-cols-4 lg:px-8">
        <div className="md:col-span-2">
          <Logo />
          <p className="mt-3 max-w-sm text-sm text-muted">
            Buy and sell locally. Our AI assistant finds matching deals and suggests a fair price for what you're selling.
          </p>
        </div>
        <nav aria-label="Marketplace">
          <h2 className="text-sm font-semibold text-fg">Marketplace</h2>
          <ul className="mt-3 space-y-2 text-sm text-muted">
            <li><Link to="/" className="hover:text-fg">Browse listings</Link></li>
            <li><Link to="/sell" className="hover:text-fg">Sell an item</Link></li>
            <li><Link to="/profile" className="hover:text-fg">My listings</Link></li>
          </ul>
        </nav>
        <nav aria-label="Account">
          <h2 className="text-sm font-semibold text-fg">Account</h2>
          <ul className="mt-3 space-y-2 text-sm text-muted">
            <li><Link to="/login" className="hover:text-fg">Log in</Link></li>
            <li><Link to="/register" className="hover:text-fg">Create account</Link></li>
          </ul>
        </nav>
      </div>
      <div className="border-t border-border">
        <p className="mx-auto max-w-7xl px-4 py-5 text-xs text-muted sm:px-6 lg:px-8">
          © {new Date().getFullYear()} DealFlow. Meet in public places and inspect items before paying.
        </p>
      </div>
    </footer>
  );
}

export default Footer;
