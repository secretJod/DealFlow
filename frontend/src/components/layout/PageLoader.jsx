import Spinner from "../ui/Spinner";

/** Suspense fallback for lazy-loaded routes. */
function PageLoader() {
  return (
    <div className="flex min-h-[50vh] items-center justify-center text-brand-600">
      <Spinner size={28} label="Loading page" />
    </div>
  );
}

export default PageLoader;
