import { format, formatDistanceToNow } from 'date-fns';
// 导入中文运行时环境
import { zhCN } from 'date-fns/locale'; 
import type React from 'react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

const SECS = 1000;
const MINS = 60 * SECS;

const STAGES: [limit: number, step: number][] = [
  [30 * SECS, 30 * SECS],
  [44 * MINS + 30 * SECS, MINS],
  [Number.MAX_SAFE_INTEGER, 30 * MINS],
];

function getNextTick(passedTime = 0) {
  const idx = STAGES.findIndex(([timeLimit], idx) => {
    return timeLimit > passedTime || idx === STAGES.length - 1;
  });
  const baseLimit = idx > 0 ? STAGES[idx - 1][0] : 0;
  const baseStep = STAGES[idx][1];
  return Math.ceil((passedTime - baseLimit + 1) / baseStep) * baseStep + baseLimit;
}

type TimeAgoProps = React.ComponentPropsWithoutRef<'time'> & {
  date: number | string | Date;
};

export const TimeAgo = ({ date, ...rest }: TimeAgoProps) => {
  const [timestamp, forceUpdate] = useState(Date.now());
  const fromTS = useMemo(() => new Date(date).valueOf(), [date]);
  const timeoutId = useRef<number>();

  const scheduleNext = useCallback(() => {
    const passedTime = Date.now() - fromTS;
    const tickValue = getNextTick(passedTime);
    timeoutId.current = window.setTimeout(() => {
      forceUpdate(Date.now());
    }, tickValue - passedTime);
  }, [fromTS]); // 注意：这里建议依赖 fromTS 

  useEffect(() => {
    scheduleNext();
    return () => clearTimeout(timeoutId.current);
  }, [fromTS, timestamp]);

  // 使用 locale: zhCN 来实现自动翻译
  // addSuffix: true 会自动加上 '...前' 或 '...后'
  const text = formatDistanceToNow(fromTS, { 
    addSuffix: true, 
    locale: zhCN 
  });

  return (
    <time 
      dateTime={format(fromTS, "yyyy-MM-dd'T'HH:mm:ss.SSSxxx")} 
      title={format(fromTS, 'PPpp', { locale: zhCN })} 
      {...rest}
    >
      {text}
    </time>
  );
};