import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";

import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "../../components/ui/dialog";
import type { ActionForm, ScreenAction } from "./types";

function FormDialog({ form, onClose }: { form: ActionForm; onClose: () => void }) {
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const entries = new FormData(event.currentTarget).entries();
    form.submit(Object.fromEntries([...entries].map(([name, value]) => [name, String(value).trim()])));
    toast.success("Saved.");
    onClose();
  };

  return (
    <Dialog open onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{form.title}</DialogTitle>
        </DialogHeader>
        <form className="stack-form" onSubmit={submit}>
          {form.fields.map((field, index) => (
            <label key={field.name} className="inline-control">
              {field.label}
              {field.options ? (
                <select name={field.name}>
                  {field.options.map((option) => (
                    <option key={option}>{option}</option>
                  ))}
                </select>
              ) : (
                <input name={field.name} required={index === 0} maxLength={120} />
              )}
            </label>
          ))}
          <DialogFooter>
            <button type="button" className="btn-outline" onClick={onClose}>
              Cancel
            </button>
            <button type="submit">Save</button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function ActionButton({ action }: { action: ScreenAction }) {
  const [asking, setAsking] = useState(false);

  if (action.to !== undefined) {
    return (
      <Link to={action.to} onClick={action.run} className={action.primary ? "btn-link btn-link--primary" : "btn-link"}>
        {action.label}
      </Link>
    );
  }
  return (
    <>
      <button type="button" className={action.primary ? undefined : "btn-outline"} onClick={() => ("form" in action ? setAsking(true) : action.run())}>
        {action.label}
      </button>
      {asking && "form" in action ? <FormDialog form={action.form} onClose={() => setAsking(false)} /> : null}
    </>
  );
}
