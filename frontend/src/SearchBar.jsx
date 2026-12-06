import { CATEGORIES } from "./api/search";

function SearchBar({ filters, onChange }) {
  const set = (key) => (e) => onChange({ ...filters, [key]: e.target.value });

  return (
    <form
      role="search"
      onSubmit={(e) => e.preventDefault()}
      className="flex flex-col md:flex-row gap-3 mb-6"
    >
      <input
        type="search"
        aria-label="Search listings"
        placeholder="Search for phones, sofas, bikes…"
        value={filters.q}
        onChange={set("q")}
        className="flex-1 border rounded px-4 py-2 focus:outline-none focus:ring-2 focus:ring-teal-700"
      />
      <select
        aria-label="Category"
        value={filters.category}
        onChange={set("category")}
        className="border rounded px-3 py-2 bg-white"
      >
        <option value="">All categories</option>
        {CATEGORIES.map((c) => (
          <option key={c} value={c}>{c}</option>
        ))}
      </select>
      <input
        type="number"
        min="0"
        aria-label="Maximum price"
        placeholder="Max ₹"
        value={filters.max_price}
        onChange={set("max_price")}
        className="md:w-32 border rounded px-3 py-2"
      />
    </form>
  );
}

export default SearchBar;
