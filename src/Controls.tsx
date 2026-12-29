import { ConfirmModal, DialogButton, showModal } from "@decky/ui";
import { ReactNode } from "react";

export function Control({ children, onClick, disabled, primary, warning }: {
  children: ReactNode; onClick: () => void; disabled?: boolean; primary?: boolean; warning?: boolean;
}) {
  return (
    <DialogButton
      style={{ minWidth: 0, width: "100%", maxWidth: "100%", margin: 0 }}
      className={["dm-button", primary && "dm-primary", warning && "dm-warning"].filter(Boolean).join(" ")}
      disabled={disabled}
      onClick={onClick}
    >
      {children}
    </DialogButton>
  );
}

export function confirm(title: string, description: string, action: () => void) {
  showModal(
    <ConfirmModal
      strTitle={title}
      strDescription={description}
      strOKButtonText="Confirm"
      strCancelButtonText="Cancel"
      bDestructiveWarning
      onOK={action}
    />,
  );
}
