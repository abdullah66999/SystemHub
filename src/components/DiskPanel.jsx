import React, { useState, useEffect, useMemo, useRef } from 'react';
import { HardDrive, Trash2, RefreshCw, FolderOpen, Gamepad2, CheckSquare, Square, ShieldAlert, FileArchive, ExternalLink } from 'lucide-react';
import { GlassTooltip } from './GlassTooltip.jsx';
import { ConfirmDialog } from './ConfirmDialog.jsx';

function formatSize(mb) {
  if (!mb || mb <= 0) return '0 МБ';
  if (mb >= 1024) return `${(mb / 1024).toFixed(2)} ГБ`;
  return `${mb.toFixed(1)} МБ`;
}

export function DiskPanel({
  metrics,
  junkItems,
  diskAnalysis,
  largeFiles,
  scanningJunk,
  cleaningJunk,
  analyzingDisk,
  scanningLargeFiles,
  isAdmin,
  onScanJunk,
  onCleanJunk,
  onAnalyzeDisk,
  onFindLargeFiles,
  onRecycleFile,
  onShowInFolder,
  onRelaunchAdmin,
}) {
  const disks = metrics?.disks || [];
  const [drive, setDrive] = useState('C:');
  const [analyzerMode, setAnalyzerMode] = useState('folders');
  const [selected, setSelected] = useState(['gpu_shaders', 'steam_cache', 'win_temp']);
  const [confirmClean, setConfirmClean] = useState(false);
  const [recycleTarget, setRecycleTarget] = useState(null);
  const didInitScan = useRef(false);

  useEffect(() => {
    if (didInitScan.current) return;
    if (!junkItems || junkItems.length === 0) {
      didInitScan.current = true;
      onScanJunk();
    }
  }, [junkItems, onScanJunk]);

  const toggleCat = (id) => {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const totalSelectedMb = useMemo(() => {
    return (junkItems || [])
      .filter((x) => selected.includes(x.id))
      .reduce((acc, x) => acc + (x.sizeMb || 0), 0);
  }, [junkItems, selected]);

  const totalFoundMb = useMemo(() => {
    return (junkItems || []).reduce((acc, x) => acc + (x.sizeMb || 0), 0);
  }, [junkItems]);

  return (
    <div className="flex flex-col gap-4 pb-4 stagger-reveal">
      {!isAdmin && (
        <div className="liquid-glass rounded-[20px] px-4 py-2.5 flex items-center justify-between gap-3 text-[12.5px]">
          <span className="inline-flex items-center gap-2 text-[var(--text-secondary)]">
            <ShieldAlert className="w-4 h-4 text-[#FF9500] shrink-0" />
            <span>Очистка системной папки Windows Temp и кэша обновлений (SoftwareDistribution) требует прав администратора</span>
          </span>
          <button
            type="button"
            onClick={onRelaunchAdmin}
            className="px-3 py-1 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12px] font-semibold ios-spring cursor-pointer shrink-0"
          >
            Режим Админа
          </button>
        </div>
      )}

      {/* Чистильщик игровых и системных кэшей */}
      <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Trash2 className="w-4.5 h-4.5 text-[#AF52DE]" />
            <span className="text-[15px] font-bold">Безопасный чистильщик кэшей</span>
            <GlassTooltip
              title="Удаляет только временный кэш"
              text="Стирает временные файлы Windows, кэш шейдеров NVIDIA/AMD, кэш браузера Steam/Discord/Chrome и краш-дампы. Игры, сохранения, пароли и логины никогда не удаляются."
            />
            {totalFoundMb > 0 && (
              <span className="px-2.5 py-0.5 rounded-full bg-[#AF52DE]/14 text-[#8944AB] dark:text-[#d8b4fe] text-[11px] font-semibold tabular-nums">
                Найдено: {formatSize(totalFoundMb)}
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={scanningJunk}
              onClick={onScanJunk}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[12px] font-medium ios-spring cursor-pointer disabled:opacity-60"
            >
              <RefreshCw className={`w-3.5 h-3.5 text-[#007AFF] ${scanningJunk ? 'animate-spin' : ''}`} />
              {scanningJunk ? 'Сканирование…' : 'Пересканировать'}
            </button>

            <button
              type="button"
              disabled={selected.length === 0 || cleaningJunk}
              onClick={() => setConfirmClean(true)}
              className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-full bg-[#007AFF] text-white text-[12.5px] font-semibold ios-spring cursor-pointer disabled:opacity-50"
            >
              <Trash2 className="w-3.5 h-3.5" />
              {cleaningJunk ? 'Очистка…' : `Очистить (${formatSize(totalSelectedMb)})`}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {(junkItems || []).map((cat, idx, arr) => {
            const isSel = selected.includes(cat.id);
            const spanFull = arr.length % 2 === 1 && idx === arr.length - 1;
            return (
              <div
                key={cat.id}
                onClick={() => toggleCat(cat.id)}
                className={`rounded-2xl bg-[var(--glass-subtle)] hover:bg-[var(--glass-hover)] px-4 py-3 flex items-center justify-between gap-3 cursor-pointer transition-all ${
                  isSel ? 'ring-1 ring-[#007AFF]' : ''
                } ${spanFull ? 'md:col-span-2' : ''}`}
              >
                <div className="min-w-0 flex flex-col gap-0.5">
                  <div className="flex items-center gap-1.5">
                    <span className="text-[13.5px] font-semibold truncate">{cat.name}</span>
                    <GlassTooltip title={cat.name} text={cat.desc} compact />
                  </div>
                  <div className="text-[11.5px] text-[var(--text-secondary)] tabular-nums">
                    Размер: <strong>{formatSize(cat.sizeMb)}</strong> · {cat.fileCount} файлов
                  </div>
                </div>
                <span className={isSel ? 'text-[#007AFF] shrink-0' : 'text-[var(--text-tertiary)] shrink-0'}>
                  {isSel ? <CheckSquare className="w-5 h-5" /> : <Square className="w-5 h-5" />}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Анализатор места «Что съело диск» */}
      <div className="liquid-glass rounded-[28px] p-5 flex flex-col gap-3.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <HardDrive className="w-4.5 h-4.5 text-[#007AFF]" />
            <span className="text-[15px] font-bold">Анализатор места «Что съело диск»</span>
            <GlassTooltip
              title="Поиск самых тяжёлых папок и игр"
              text="Быстро просчитывает установленные игры Steam/Games, папки профиля (Загрузки, AppData, Видео) и корневые директории диска, чтобы сразу видеть, куда ушли гигабайты."
            />
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <div className="inline-flex items-center gap-0.5 p-1 rounded-full liquid-pill">
              {[
                { id: 'folders', label: 'Крупные папки' },
                { id: 'files', label: 'Файлы >300 МБ' },
              ].map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setAnalyzerMode(m.id)}
                  className={`px-3 py-1 rounded-full text-[11.5px] font-semibold ios-spring cursor-pointer ${
                    analyzerMode === m.id
                      ? 'bg-[var(--text-primary)] text-[var(--bg-base)]'
                      : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>

            <select
              value={drive}
              onChange={(e) => setDrive(e.target.value)}
              aria-label="Выбор диска"
              className="px-3 py-1.5 rounded-full liquid-pill text-[12px] font-medium bg-transparent text-[var(--text-primary)] cursor-pointer outline-none"
            >
              {(disks.length > 0 ? disks : [{ mount: 'C:' }]).map((d) => (
                <option key={d.mount} value={d.mount} className="text-black bg-white">
                  Диск {d.mount} {d.freeGb !== undefined ? `(своб. ${d.freeGb} ГБ)` : ''}
                </option>
              ))}
            </select>

            <button
              type="button"
              disabled={analyzerMode === 'folders' ? analyzingDisk : scanningLargeFiles}
              onClick={() => (analyzerMode === 'folders' ? onAnalyzeDisk(drive) : onFindLargeFiles?.(drive))}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-[var(--text-primary)] text-[var(--bg-base)] text-[12px] font-semibold ios-spring cursor-pointer disabled:opacity-60"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${(analyzerMode === 'folders' ? analyzingDisk : scanningLargeFiles) ? 'animate-spin' : ''}`} />
              {(analyzerMode === 'folders' ? analyzingDisk : scanningLargeFiles) ? 'Анализ…' : 'Сканировать'}
            </button>
          </div>
        </div>

        {analyzerMode === 'folders' ? (
          !diskAnalysis ? (
            <div className="rounded-2xl bg-[var(--glass-subtle)] px-4 py-8 text-center text-[12.5px] text-[var(--text-secondary)]">
              Выберите диск и нажмите «Сканировать», чтобы увидеть топ самых крупных папок и игр
            </div>
          ) : diskAnalysis.ok === false ? (
            <div className="rounded-2xl bg-[#FF3B30]/12 px-4 py-3 text-[12.5px] text-[#FF3B30]">
              {diskAnalysis.error || 'Не удалось проанализировать диск'}
            </div>
          ) : (
            <div className="flex flex-col gap-2">
              {(diskAnalysis.items || []).map((item) => (
                <div key={item.path} className="rounded-2xl bg-[var(--glass-subtle)] px-4 py-2.5 flex flex-col gap-1.5">
                  <div className="flex items-center justify-between gap-2 text-[13px]">
                    <div className="flex items-center gap-2 min-w-0">
                      {item.kind === 'game' ? (
                        <Gamepad2 className="w-4 h-4 text-[#34C759] shrink-0" />
                      ) : (
                        <FolderOpen className="w-4 h-4 text-[#007AFF] shrink-0" />
                      )}
                      <span className="font-semibold truncate">{item.label}</span>
                      <span className="text-[11px] text-[var(--text-tertiary)] truncate hidden sm:inline">{item.path}</span>
                    </div>
                    <span className="font-bold tabular-nums shrink-0">{item.sizeGb} ГБ</span>
                  </div>
                  <div className="w-full h-1.5 rounded-full bg-[var(--glass-hover)] overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all duration-300"
                      style={{
                        width: `${Math.max(3, item.sharePct || 0)}%`,
                        background: item.kind === 'game' ? '#34C759' : item.kind === 'system' ? '#AF52DE' : '#007AFF',
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )
        ) : !largeFiles ? (
          <div className="rounded-2xl bg-[var(--glass-subtle)] px-4 py-8 text-center text-[12.5px] text-[var(--text-secondary)]">
            Нажмите «Сканировать», чтобы найти забытые гигантские файлы (&gt; 300 МБ: записи OBS, ISO, архивы) на диске {drive}
          </div>
        ) : (largeFiles.files || []).length === 0 ? (
          <div className="rounded-2xl bg-[#34C759]/10 px-4 py-6 text-center text-[12.5px] text-[#1e9e42] dark:text-[#4ade80]">
            Крупных пользовательских файлов больше 300 МБ на диске {largeFiles.drive} не найдено.
          </div>
        ) : (
          <div className="flex flex-col gap-2">
            {(largeFiles.files || []).map((f) => (
              <div key={f.path} className="rounded-2xl bg-[var(--glass-subtle)] px-4 py-2.5 flex items-center justify-between gap-3">
                <div className="min-w-0 flex items-center gap-2.5">
                  <FileArchive className="w-4 h-4 text-[#FF9500] shrink-0" />
                  <div className="min-w-0">
                    <div className="text-[13px] font-semibold truncate">{f.name}</div>
                    <div className="text-[11px] text-[var(--text-tertiary)] truncate">{f.path}</div>
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="text-[12.5px] font-bold tabular-nums">
                    {f.sizeMb >= 1024 ? `${f.sizeGb} ГБ` : `${f.sizeMb} МБ`}
                  </span>
                  <button
                    type="button"
                    onClick={() => onShowInFolder?.(f.path)}
                    title="Показать в папке"
                    className="p-1.5 rounded-full liquid-pill hover:bg-[var(--glass-hover)] text-[var(--text-secondary)] hover:text-[#007AFF] ios-spring cursor-pointer"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setRecycleTarget(f)}
                    title="Переместить в Корзину"
                    className="p-1.5 rounded-full liquid-pill hover:bg-[#FF3B30]/15 text-[var(--text-secondary)] hover:text-[#FF3B30] ios-spring cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <ConfirmDialog
        open={confirmClean}
        title="Очистить выбранные кэши?"
        message={`Будут удалены временные кэши выбранных категорий (~${formatSize(totalSelectedMb)}). Активные файлы открытых программ безопасно пропускаются.`}
        confirmLabel="Очистить"
        danger={false}
        onConfirm={() => {
          setConfirmClean(false);
          onCleanJunk(selected);
        }}
        onCancel={() => setConfirmClean(false)}
      />

      <ConfirmDialog
        open={Boolean(recycleTarget)}
        title="Переместить файл в Корзину?"
        message={recycleTarget ? `Файл «${recycleTarget.name}» (${recycleTarget.sizeMb >= 1024 ? `${recycleTarget.sizeGb} ГБ` : `${recycleTarget.sizeMb} МБ`}) отправится в Корзину Windows — при желании его можно восстановить.` : ''}
        confirmLabel="В Корзину"
        danger
        onConfirm={() => {
          const target = recycleTarget;
          setRecycleTarget(null);
          if (target) onRecycleFile?.(target.path);
        }}
        onCancel={() => setRecycleTarget(null)}
      />
    </div>
  );
}
