import React, { useEffect, useRef, useId } from 'react';

/**
 * Нативный диалог подтверждения (<dialog closedby="any"> + showModal),
 * с возвратом к безопасному действию по умолчанию и fallback для light-dismiss.
 */
export function ConfirmDialog({ open, title, message, confirmLabel = 'Подтвердить', danger = true, onConfirm, onCancel }) {
  const dialogRef = useRef(null);
  const titleId = useId();

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open && !dlg.open) {
      dlg.returnValue = '';
      dlg.showModal();
    } else if (!open && dlg.open) {
      dlg.close('cancel');
    }
  }, [open]);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;

    const handleClose = () => {
      const val = dlg.returnValue;
      dlg.returnValue = '';
      if (val === 'confirm') onConfirm?.();
      else onCancel?.();
    };

    dlg.addEventListener('close', handleClose);

    // Fallback для браузеров без поддержки <dialog closedby="any">
    let cleanupBackdrop = () => {};
    if (!('closedBy' in HTMLDialogElement.prototype)) {
      const outside = (e) => {
        const r = dlg.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      let downOut = false;
      const onDown = (e) => { downOut = outside(e); };
      const onUp = (e) => { if (downOut && outside(e)) dlg.close('cancel'); };
      dlg.addEventListener('pointerdown', onDown);
      dlg.addEventListener('pointerup', onUp);
      cleanupBackdrop = () => {
        dlg.removeEventListener('pointerdown', onDown);
        dlg.removeEventListener('pointerup', onUp);
      };
    }

    return () => {
      dlg.removeEventListener('close', handleClose);
      cleanupBackdrop();
    };
  }, [onConfirm, onCancel]);

  return (
    <dialog ref={dialogRef} closedby="any" aria-labelledby={titleId} className="glass-dialog">
      <div className="liquid-glass-strong rounded-[28px] p-6 flex flex-col gap-4">
        <div className="flex flex-col gap-1.5">
          <h1 id={titleId} className="text-[18px] font-bold tracking-tight">
            {title}
          </h1>
          <p className="text-[13px] leading-relaxed text-[var(--text-secondary)]">{message}</p>
        </div>
        <form method="dialog" className="flex items-center justify-end gap-2.5 pt-1">
          <button
            value="cancel"
            autoFocus
            className="px-4 py-2 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[13px] font-semibold ios-spring cursor-pointer"
          >
            Отмена
          </button>
          <button
            value="confirm"
            className={`px-5 py-2 rounded-full text-[13px] font-semibold ios-spring cursor-pointer ${
              danger ? 'bg-[#FF3B30] text-white' : 'bg-[var(--text-primary)] text-[var(--bg-base)]'
            }`}
          >
            {confirmLabel}
          </button>
        </form>
      </div>
    </dialog>
  );
}
