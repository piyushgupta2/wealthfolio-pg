import {
  workspaceApi,
  WorkspaceError,
  type WorkspaceSettings,
} from "@/api/workspace";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@wealthfolio/ui/components/ui/button";
import { Input } from "@wealthfolio/ui/components/ui/input";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { CurrencySelect, Field, RequestError } from "./form-fields";

interface SettingsFormValues {
  baseCurrency: string;
  timezone: string;
}

const suggestedTimezones = Array.from(
  new Set([
    "UTC",
    "Asia/Kolkata",
    Intl.DateTimeFormat().resolvedOptions().timeZone,
    ...(typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : []),
  ]),
).sort();

function SettingsForm({ current }: { current: WorkspaceSettings }) {
  const queryClient = useQueryClient();
  const [failure, setFailure] = useState<unknown>();
  const [saved, setSaved] = useState(false);
  const { register, handleSubmit, reset, setError, formState } = useForm<SettingsFormValues>({
    defaultValues: { baseCurrency: current.baseCurrency ?? "", timezone: current.timezone ?? "" },
  });
  const { errors, isSubmitting, isDirty } = formState;
  const save = handleSubmit(async (values) => {
    setFailure(undefined);
    setSaved(false);
    try {
      const settings = await workspaceApi.saveSettings({
        ...values,
        timezone: values.timezone.trim(),
      });
      queryClient.setQueryData(["python-workspace", "settings"], settings);
      reset({ baseCurrency: settings.baseCurrency ?? "", timezone: settings.timezone ?? "" });
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
      void queryClient.invalidateQueries({ queryKey: ["portfolio"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      void queryClient.invalidateQueries({ queryKey: ["planning"] });
      setSaved(true);
    } catch (error) {
      if (error instanceof WorkspaceError) {
        for (const field of ["baseCurrency", "timezone"] as const) {
          if (error.fields[field])
            setError(field, { type: "server", message: error.fields[field] });
        }
      }
      setFailure(error);
    }
  });
  return (
    <form onSubmit={save} className="grid gap-5" noValidate>
      <p className="text-muted-foreground text-sm">Base currency controls portfolio calculations. The INR/USD switch on Overview changes display only. Changing base currency or timezone affects calculations and requires a portfolio rebuild.</p>
      <p className="text-muted-foreground text-sm">Current: {current.baseCurrency ?? "Not set"} · {current.timezone ?? "Not set"}</p>
      <fieldset disabled={isSubmitting} className="grid gap-4 sm:grid-cols-2">
        <Field id="workspace-currency" label="Base currency" error={errors.baseCurrency?.message}>
          <CurrencySelect
            {...register("baseCurrency", { required: "Choose a currency." })}
            id="workspace-currency"
            aria-describedby={errors.baseCurrency ? "workspace-currency-error" : undefined}
            aria-invalid={Boolean(errors.baseCurrency)}
          />
        </Field>
        <Field id="workspace-timezone" label="Timezone" error={errors.timezone?.message}>
          <Input
            {...register("timezone", { required: "Enter a timezone." })}
            list="workspace-timezones"
            placeholder="Asia/Kolkata"
            id="workspace-timezone"
            aria-describedby={errors.timezone ? "workspace-timezone-error" : undefined}
            aria-invalid={Boolean(errors.timezone)}
          />
          <datalist id="workspace-timezones">
            {suggestedTimezones.map((zone) => (
              <option value={zone} key={zone} />
            ))}
          </datalist>
        </Field>
      </fieldset>
      <RequestError error={failure} />
      {Boolean(failure) && (
        <p className="text-muted-foreground text-sm">
          Saved preferences: {current.baseCurrency ?? "No base currency"} ·{" "}
          {current.timezone ?? "No timezone"}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={isSubmitting || !isDirty}>
          {isSubmitting ? "Saving…" : "Save settings"}
        </Button>
        {saved && !isDirty && (
          <p role="status" className="text-sm">
            Settings saved.
          </p>
        )}
      </div>
    </form>
  );
}

export function Settings() {
  const settings = useQuery({
    queryKey: ["python-workspace", "settings"],
    queryFn: workspaceApi.getSettings,
  });
  return (
    <div className="grid gap-6">
      <h1 className="workspace-title">Settings</h1>
      <section className="workspace-panel grid gap-5" aria-labelledby="preferences-heading">
        <h2 id="preferences-heading" className="text-lg font-semibold">
          Workspace preferences
        </h2>
        {settings.isPending && <p role="status">Loading settings…</p>}
        <RequestError error={settings.error} />
        {settings.isError && (
          <Button
            className="justify-self-start"
            variant="outline"
            onClick={() => void settings.refetch()}
          >
            Retry loading settings
          </Button>
        )}
        {settings.data && <SettingsForm current={settings.data} />}
      </section>
    </div>
  );
}
