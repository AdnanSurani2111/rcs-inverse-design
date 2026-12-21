import { useRef, useState } from 'react';
import { UploadCloud, FileSpreadsheet } from 'lucide-react';
import clsx from 'clsx';

interface Props {
  onFile: (f: File) => void;
  accept?: string;
  busy?: boolean;
  hint?: string;
  compact?: boolean;
  invalid?: boolean;
}

export default function Dropzone({ onFile, accept = '.csv,.xlsx', busy, hint, compact, invalid }: Props) {
  const [drag, setDrag] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const click = () => inputRef.current?.click();
  const onDrop = (e: React.DragEvent) => {
    e.preventDefault(); setDrag(false);
    const f = e.dataTransfer.files?.[0];
    if (f) onFile(f);
  };
  return (
    <div onClick={click}
         onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
         onDragLeave={() => setDrag(false)}
         onDrop={onDrop}
         className={clsx('dropzone', compact && '!p-5', drag && 'dropzone-active', invalid && '!border-rose-500 bg-rose-50/40 dark:bg-rose-900/10', busy && 'opacity-60 cursor-wait')}>
      <input ref={inputRef} type="file" accept={accept} className="hidden"
             onChange={(e) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = ''; }}/>
      <div className="flex flex-col items-center gap-3">
        <div className="w-14 h-14 rounded-full bg-brand-100 dark:bg-brand-900/40 flex items-center justify-center text-brand-700 dark:text-brand-300">
          <UploadCloud size={26}/>
        </div>
        <div>
          <div className="font-medium text-ink-900 dark:text-ink-100">
            {busy ? 'Uploading…' : (drag ? 'Drop the file here' : 'Click to upload or drag & drop')}
          </div>
          <div className="text-xs text-ink-500 mt-1 flex items-center gap-1 justify-center">
            <FileSpreadsheet size={12}/> {hint ?? 'CSV or XLSX'}
          </div>
        </div>
      </div>
    </div>
  );
}
