"use client";

import { Mark } from "./icons";
import UploadPanel from "./UploadPanel";

export default function Rail({
  requireApproval,
  onRequireApproval,
}: {
  requireApproval: boolean;
  onRequireApproval: (v: boolean) => void;
}) {
  return (
    <aside className="rail" aria-label="Library and settings">
      <div className="brand">
        <Mark />
        <b>InsightForge</b>
      </div>
      <div className="rail-scroll">
        <UploadPanel />
      </div>
      <div className="rail-foot">
        <div className="switch-row">
          <label id="appr-l" htmlFor="appr">
            Review before release
          </label>
          <button
            id="appr"
            type="button"
            role="switch"
            aria-checked={requireApproval}
            aria-labelledby="appr-l"
            className="switch"
            onClick={() => onRequireApproval(!requireApproval)}
          />
          <p>Pause every answer for your approval. Long reports always pause.</p>
        </div>
      </div>
    </aside>
  );
}
