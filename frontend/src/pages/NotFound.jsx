import { Button, EmptyState } from "../components/ui";

function NotFound() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-16">
      <EmptyState icon="search" title="Page not found" description="The page you're looking for doesn't exist or has moved." action={<Button to="/">Back to browsing</Button>} />
    </div>
  );
}

export default NotFound;
