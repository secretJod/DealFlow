import { useState } from "react";
import { deleteListing, errorMessage } from "../api/listings";
import { Button, Modal, useToast } from "./ui";

/** Confirmation dialog for deleting a listing. Calls onDeleted(id) on success. */
function ConfirmDelete({ listing, onClose, onDeleted }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  const confirm = async () => {
    setBusy(true);
    try {
      await deleteListing(listing.id);
      toast.success(`“${listing.title}” was deleted.`);
      onDeleted(listing.id);
    } catch (err) {
      toast.error(
        err.response?.status === 403 ? "You can only delete your own listings." : errorMessage(err, "Couldn't delete the listing."),
      );
      setBusy(false);
    }
  };

  return (
    <Modal
      open={Boolean(listing)}
      onClose={busy ? () => {} : onClose}
      title="Delete this listing?"
      size="sm"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>Cancel</Button>
          <Button variant="danger" onClick={confirm} loading={busy}>Delete</Button>
        </>
      }
    >
      <p className="text-sm text-muted">
        “<span className="font-medium text-fg">{listing?.title}</span>” will be removed permanently. This can't be undone.
      </p>
    </Modal>
  );
}

export default ConfirmDelete;
