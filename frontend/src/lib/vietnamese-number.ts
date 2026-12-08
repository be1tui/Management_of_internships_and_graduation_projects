const DIGIT_WORDS = [
  'không',
  'một',
  'hai',
  'ba',
  'bốn',
  'năm',
  'sáu',
  'bảy',
  'tám',
  'chín',
];

/**
 * Chuyển đổi điểm số hệ 10 (0.0..10.0) sang chuỗi chữ tiếng Việt chuẩn Biên bản ĐH Vinh.
 */
export function scoreToVietnameseWords(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return 'Chưa có điểm';
  }
  const clamped = Math.max(0, Math.min(10, Math.round(value * 100) / 100));
  const normalized = clamped.toFixed(2).replace(/\.?0+$/, '');
  if (!normalized.includes('.')) {
    const intVal = Number(normalized);
    if (intVal === 10) return 'Mười';
    const word = DIGIT_WORDS[intVal] ?? String(intVal);
    return word.charAt(0).toUpperCase() + word.slice(1);
  }
  const [intStr, fracStr] = normalized.split('.');
  const intVal = Number(intStr);
  const prefix =
    intVal === 10
      ? 'Mười'
      : (DIGIT_WORDS[intVal] ?? intStr).replace(/^./, (c) => c.toUpperCase());
  const fracWords: string[] = [];
  for (let i = 0; i < fracStr.length; i += 1) {
    const d = Number(fracStr[i]);
    if (i > 0 && d === 5 && Number(fracStr[i - 1]) >= 1) {
      fracWords.push('lăm');
    } else {
      fracWords.push(DIGIT_WORDS[d] ?? fracStr[i]);
    }
  }
  return `${prefix} phẩy ${fracWords.join(' ')}`;
}
