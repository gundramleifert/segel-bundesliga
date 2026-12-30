import { Button, Modal } from "@heroui/react";
import type { ReactNode } from "react";

/** A step that changes what someone else holds asks first, in a modal: the question
 *  naming who and what, the consequence in a line, *Cancel* and the action — taking a
 *  judge off an event's jury, withdrawing a request (Stories JU-3, JU-5; the owner asked
 *  for a modal, 2026-12-23). Controlled: open while `question` is set; one dialog serves
 *  every row of a list, the row's button only says which.
 *
 *  `ConfirmButton` asks in place instead, for an action on the thing the button sits on.
 *  `testId` names the dialog; its buttons are `-confirm` and `-cancel`. */
export function ConfirmDialog({
  question,
  consequence,
  confirmLabel,
  cancelLabel,
  onConfirm,
  onCancel,
  busy = false,
  testId,
}: {
  /** The question; the dialog is open while it is set. */
  question: string | null;
  consequence: ReactNode;
  confirmLabel: string;
  cancelLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
  busy?: boolean;
  testId: string;
}) {
  return (
    <Modal.Backdrop isOpen={question !== null} onOpenChange={(open) => !open && onCancel()}>
      <Modal.Container placement="center" size="md">
        <Modal.Dialog data-testid={testId}>
          <Modal.Header>
            <Modal.Heading>{question}</Modal.Heading>
          </Modal.Header>
          <Modal.Body>
            <p className="text-sm text-muted">{consequence}</p>
          </Modal.Body>
          <Modal.Footer>
            <Button variant="ghost" isDisabled={busy} onPress={onCancel} data-testid={`${testId}-cancel`}>
              {cancelLabel}
            </Button>
            <Button variant="danger" isDisabled={busy} onPress={onConfirm} data-testid={`${testId}-confirm`}>
              {confirmLabel}
            </Button>
          </Modal.Footer>
        </Modal.Dialog>
      </Modal.Container>
    </Modal.Backdrop>
  );
}
