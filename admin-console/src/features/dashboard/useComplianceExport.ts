import { useState } from "react";
import { toast } from "sonner";

import { apiClient } from "../../api/client";
import { useAuth } from "../../state/AuthContext";

/** Downloads the compliance CSV for the chosen window. */
export function useComplianceExport(periodDays: number): { isExporting: boolean; download: () => Promise<void> } {
  const { token } = useAuth();
  const [isExporting, setIsExporting] = useState(false);

  async function download() {
    if (!token || isExporting) return;
    try {
      setIsExporting(true);
      const blob = await apiClient.getBlob(`/api/v1/analytics/compliance/export?period_days=${periodDays}`, token);
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "compliance-report.csv";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to export compliance report");
    } finally {
      setIsExporting(false);
    }
  }

  return { isExporting, download };
}
