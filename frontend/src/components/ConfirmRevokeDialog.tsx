import { useEffect, useRef } from "react";
import { ShieldOff } from "lucide-react";

interface ConfirmRevokeDialogProps {
  open: boolean;
  mandateId: string | null;
  onCancel: () => void;
  onConfirm: (mandateId: string) => void;
}

/**
 * Native <dialog> modal following modern-web-guidance:
 * - Opened via showModal() for built-in inert background, top-layer, focus return, and Esc dismiss.
 * - No redundant role="dialog" or aria-modal.
 * - Safe action ("Hủy bỏ") receives autoFocus.
 * - returnValue is reset on close so stale values never leak.
 */
export function ConfirmRevokeDialog({
  open,
  mandateId,
  onCancel,
  onConfirm,
}: ConfirmRevokeDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  const handleClose = () => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const choice = dialog.returnValue;
    dialog.returnValue = "";
    if (choice === "revoke" && mandateId) {
      onConfirm(mandateId);
    } else {
      onCancel();
    }
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="revoke-dialog-title"
      onClose={handleClose}
    >
      <div className="dialog-body">
        <h1 id="revoke-dialog-title" className="dialog-title">
          <ShieldOff
            size={20}
            aria-hidden="true"
            style={{ verticalAlign: "text-bottom", marginRight: "0.4rem", color: "#dc2626" }}
          />
          Thu hồi giấy ủy quyền ngay lập tức?
        </h1>
        <p style={{ margin: "0.5rem 0 0", fontSize: "0.9rem", color: "var(--text-secondary)" }}>
          Thu hồi có hiệu lực <strong>ngay lập tức</strong> đối với mọi đề nghị thanh toán chưa
          thực thi gắn với giấy ủy quyền{" "}
          <code className="mono">{mandateId ?? ""}</code>. Trợ lý AI sẽ không thể tiếp tục tạo đề
          nghị dưới ủy quyền này.
        </p>

        <form method="dialog" className="dialog-actions">
          <button
            type="submit"
            value="cancel"
            className="btn btn-secondary"
            autoFocus
          >
            Giữ nguyên
          </button>
          <button type="submit" value="revoke" className="btn btn-danger">
            Xác nhận thu hồi ngay
          </button>
        </form>
      </div>
    </dialog>
  );
}
