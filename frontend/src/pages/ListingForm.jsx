import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { createListing, getListing, updateListing, errorMessage, CATEGORIES, CITIES } from "../api/listings";
import { mediaUrl } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { formatPrice } from "../lib/format";
import { cn } from "../lib/cn";
import { Button, Card, EmptyState, Icon, Input, Select, Skeleton, Textarea, useToast } from "../components/ui";

const STEPS = ["Details", "Price & location", "Photo", "Review"];
const MAX_IMAGE_MB = 5;
const EMPTY = { title: "", category: "", description: "", price: "", location: "" };

function validate(step, v) {
  const e = {};
  if (step === 0) {
    if (v.title.trim().length < 3) e.title = "Give your listing a title (at least 3 characters).";
    else if (v.title.length > 200) e.title = "Keep the title under 200 characters.";
    if (!v.category) e.category = "Pick a category.";
    if (v.description.trim().length < 10) e.description = "Describe the item in a sentence or two (10+ characters).";
  }
  if (step === 1) {
    const p = Number(v.price);
    if (v.price === "" || !Number.isFinite(p) || p <= 0) e.price = "Enter a price greater than 0.";
    else if (p > 100000000) e.price = "That price looks too high.";
    if (v.location.trim().length < 2) e.location = "Enter the city where buyers can pick it up.";
  }
  return e;
}

/** Create (/sell) and edit (/listings/:id/edit) a listing. */
function ListingForm() {
  const { id } = useParams();
  const isEdit = Boolean(id);
  const navigate = useNavigate();
  const toast = useToast();
  const { username } = useAuth();
  const [values, setValues] = useState(EMPTY);
  const [image, setImage] = useState(null); // File
  const [preview, setPreview] = useState(""); // object URL or existing image URL
  const [step, setStep] = useState(0);
  const [errors, setErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [load, setLoad] = useState(isEdit ? "loading" : "ready");
  const [dragOver, setDragOver] = useState(false);
  const fileRef = useRef(null);
  const headingRef = useRef(null);

  useEffect(() => {
    if (!isEdit) return;
    const controller = new AbortController();
    getListing(id, { signal: controller.signal })
      .then((l) => {
        if (username && l.owner && l.owner !== username) return setLoad("forbidden");
        setValues({ title: l.title || "", category: l.category || "", description: l.description || "", price: String(Number(l.price) || ""), location: l.location || "" });
        setPreview(l.image_url || l.image ? mediaUrl(l.image_url || l.image) : "");
        setLoad("ready");
      })
      .catch((err) => err.name !== "CanceledError" && setLoad("error"));
    return () => controller.abort();
  }, [id, isEdit, username]);

  // Revoke object URLs we created.
  useEffect(() => () => preview.startsWith("blob:") && URL.revokeObjectURL(preview), [preview]);

  useEffect(() => headingRef.current?.focus(), [step]);

  const set = (k) => (e) => {
    setValues((v) => ({ ...v, [k]: e.target.value }));
    if (errors[k]) setErrors((x) => ({ ...x, [k]: undefined }));
  };

  const pickFile = (file) => {
    if (!file) return;
    if (!file.type.startsWith("image/")) return setErrors({ image: "Please choose an image file (JPG, PNG or WebP)." });
    if (file.size > MAX_IMAGE_MB * 1024 * 1024) return setErrors({ image: `Images must be under ${MAX_IMAGE_MB} MB.` });
    setErrors({});
    setImage(file);
    setPreview(URL.createObjectURL(file));
  };

  const next = () => {
    const e = validate(step, values);
    setErrors(e);
    if (Object.keys(e).length === 0) setStep((s) => Math.min(s + 1, STEPS.length - 1));
  };
  const back = () => setStep((s) => Math.max(s - 1, 0));

  const submit = async () => {
    for (const s of [0, 1]) {
      const e = validate(s, values);
      if (Object.keys(e).length) {
        setErrors(e);
        setStep(s);
        return;
      }
    }
    setSubmitting(true);
    const fields = { ...values, title: values.title.trim(), location: values.location.trim(), ...(image ? { image } : {}) };
    try {
      const saved = isEdit ? await updateListing(id, fields) : await createListing(fields);
      toast.success(isEdit ? "Your changes are saved." : "Your listing is live!");
      navigate(`/listings/${saved?.id ?? id}`, { replace: true });
    } catch (err) {
      const status = err.response?.status;
      toast.error(
        status === 401 ? "Your session expired. Please log in again." : status === 403 ? "You can only edit your own listings." : errorMessage(err, "Couldn't save your listing."),
      );
      setSubmitting(false);
    }
  };

  if (load === "loading") {
    return <div className="mx-auto max-w-2xl space-y-4 px-4 py-10"><Skeleton className="h-8 w-56" /><Skeleton className="h-80 w-full rounded-xl" /></div>;
  }
  if (load !== "ready") {
    return (
      <div className="mx-auto max-w-2xl px-4 py-16">
        <EmptyState
          tone="danger"
          icon="alert"
          title={load === "forbidden" ? "You can't edit this listing" : "Couldn't load this listing"}
          description={load === "forbidden" ? "Only the seller can make changes." : "It may have been removed."}
          action={<Button to="/profile">Go to my listings</Button>}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl px-4 py-8 sm:py-10">
      <h1 className="text-3xl font-bold tracking-tight text-fg">{isEdit ? "Edit listing" : "Sell something"}</h1>
      <p className="mt-1 text-muted">{isEdit ? "Update the details buyers see." : "It takes about a minute. Good photos sell faster."}</p>

      <ol className="mt-6 flex items-center gap-2" aria-label="Progress">
        {STEPS.map((label, i) => (
          <li key={label} className="flex flex-1 flex-col gap-1.5" aria-current={i === step ? "step" : undefined}>
            <span className={cn("h-1.5 rounded-full transition-colors", i <= step ? "bg-brand-600" : "bg-surface-2")} />
            <span className={cn("hidden text-xs font-medium sm:block", i === step ? "text-fg" : "text-muted")}>{i + 1}. {label}</span>
          </li>
        ))}
      </ol>

      <Card className="mt-6">
        <h2 ref={headingRef} tabIndex={-1} className="mb-5 text-lg font-semibold text-fg outline-none">
          <span className="sr-only">Step {step + 1} of {STEPS.length}: </span>{STEPS[step]}
        </h2>

        <form onSubmit={(e) => { e.preventDefault(); if (step < STEPS.length - 1) next(); else submit(); }} noValidate className="space-y-5">
          {step === 0 && (
            <>
              <Input label="Title" required value={values.title} onChange={set("title")} error={errors.title} placeholder="e.g. Trek road bike, 54cm, barely used" maxLength={200} autoFocus />
              <Select label="Category" required value={values.category} onChange={set("category")} error={errors.category}>
                <option value="">Choose a category</option>
                {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </Select>
              <Textarea label="Description" required rows={5} value={values.description} onChange={set("description")} error={errors.description} hint="Condition, age, what's included, reason for selling." />
            </>
          )}

          {step === 1 && (
            <>
              <Input label="Price (₹)" required type="number" inputMode="decimal" min="1" step="1" value={values.price} onChange={set("price")} error={errors.price} leading={<span className="text-sm font-semibold">₹</span>} hint={values.price ? formatPrice(values.price) : "Not sure? Ask the AI assistant for a fair price."} />
              <Input label="City" required list="form-cities" value={values.location} onChange={set("location")} error={errors.location} leading={<Icon name="pin" size={16} />} placeholder="e.g. Pune" />
              <datalist id="form-cities">{CITIES.map((c) => <option key={c} value={c} />)}</datalist>
            </>
          )}

          {step === 2 && (
            <div>
              <div
                onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
                onDragLeave={() => setDragOver(false)}
                onDrop={(e) => { e.preventDefault(); setDragOver(false); pickFile(e.dataTransfer.files?.[0]); }}
                className={cn("relative overflow-hidden rounded-xl border-2 border-dashed transition-colors", dragOver ? "border-brand-500 bg-brand-50 dark:bg-brand-900/30" : "border-border")}
              >
                {preview ? (
                  <img src={preview} alt="Preview of your listing photo" className="aspect-[4/3] w-full object-cover" />
                ) : (
                  <div className="flex aspect-[4/3] flex-col items-center justify-center gap-2 p-6 text-center text-muted">
                    <Icon name="upload" size={32} strokeWidth={1.5} />
                    <p className="font-medium text-fg">Drag a photo here</p>
                    <p className="text-sm">JPG, PNG or WebP, up to {MAX_IMAGE_MB} MB</p>
                  </div>
                )}
              </div>
              <input ref={fileRef} id="photo" type="file" accept="image/*" className="sr-only" onChange={(e) => pickFile(e.target.files?.[0])} />
              <div className="mt-3 flex flex-wrap gap-2">
                <Button variant="secondary" onClick={() => fileRef.current?.click()}>
                  <Icon name="image" size={16} /> {preview ? "Change photo" : "Choose photo"}
                </Button>
                {image && <Button variant="ghost" onClick={() => { setImage(null); setPreview(""); }}>Remove</Button>}
              </div>
              {errors.image && <p role="alert" className="mt-2 text-sm font-medium text-danger">{errors.image}</p>}
              {!preview && <p className="mt-2 text-xs text-muted">Optional, but listings with photos get far more replies.</p>}
            </div>
          )}

          {step === 3 && (
            <div className="overflow-hidden rounded-xl border border-border">
              {preview && <img src={preview} alt="" className="aspect-[16/9] w-full object-cover" />}
              <dl className="divide-y divide-border text-sm">
                {[["Title", values.title], ["Category", values.category], ["Price", formatPrice(values.price)], ["City", values.location], ["Description", values.description]].map(([k, v]) => (
                  <div key={k} className="grid grid-cols-3 gap-3 px-4 py-3">
                    <dt className="text-muted">{k}</dt>
                    <dd className="col-span-2 whitespace-pre-wrap break-words text-fg">{v}</dd>
                  </div>
                ))}
              </dl>
            </div>
          )}

          <div className="flex items-center justify-between gap-3 border-t border-border pt-5">
            {step > 0 ? <Button variant="ghost" onClick={back} disabled={submitting}><Icon name="chevronLeft" size={16} /> Back</Button> : <span />}
            {step < STEPS.length - 1 ? (
              <Button type="submit">Continue <Icon name="chevronRight" size={16} /></Button>
            ) : (
              <Button type="submit" loading={submitting}>{isEdit ? "Save changes" : "Publish listing"}</Button>
            )}
          </div>
        </form>
      </Card>
    </div>
  );
}

export default ListingForm;
