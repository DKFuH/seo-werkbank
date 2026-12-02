import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { api } from "../lib/api";
import Maintenance from "../pages/Maintenance";

vi.mock("../lib/context", () => ({ useAuth: () => ({ user: { is_admin: true } }) }));
vi.mock("../lib/api", () => ({ api: { get: vi.fn(), post: vi.fn() } }));

describe("Docker-Wartung", () => {
  it("uses the displayed backup and asks for confirmation before restarting the app", async () => {
    const backupId = "20201201T000000Z-abcd1234";
    const actions = ["verify_backup", "restart_app"];
    const result = {
      enabled: true, online: true, busy: false, project: "seo-werkbank-full", actions, latest: null,
    };
    vi.mocked(api.get).mockImplementation(async (path) => path.endsWith("/actions") ? result : ({
      available: true, fresh: true, status: { backup: { last_backup_id: backupId } },
    }));
    vi.mocked(api.post).mockResolvedValue({ phase: "queued" });
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const user = userEvent.setup();
    try {
      render(<QueryClientProvider client={client}><Maintenance /></QueryClientProvider>);
      const verify = await screen.findByRole("button", { name: "Backup prüfen" });
      await waitFor(() => expect(verify).toBeEnabled());
      await user.click(verify);
      expect(api.post).toHaveBeenLastCalledWith("/admin/maintenance/actions", {
        action: "verify_backup", backup_id: backupId, confirmed: false,
      });

      const restart = screen.getByRole("button", { name: "App neu starten" });
      await waitFor(() => expect(restart).toBeEnabled());
      await user.click(restart);
      expect(api.post).toHaveBeenCalledTimes(1);
      await user.click(restart);
      expect(api.post).toHaveBeenLastCalledWith("/admin/maintenance/actions", {
        action: "restart_app", backup_id: undefined, confirmed: true,
      });
    } finally {
      confirm.mockRestore();
      client.clear();
    }
  });
});
