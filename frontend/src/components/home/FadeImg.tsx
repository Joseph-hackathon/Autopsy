"use client";

import { useEffect, useRef, useState } from "react";

/** An image that fades in once decoded. Works when the image was already cached before hydration. */
export default function FadeImg(props: React.ImgHTMLAttributes<HTMLImageElement>) {
  const ref = useRef<HTMLImageElement>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const el = ref.current;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- image may have loaded before hydration
    if (el?.complete && el.naturalWidth > 0) setReady(true);
  }, []);
  const { className = "", onLoad, ...rest } = props;
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img ref={ref} {...rest} className={`${className} fade-img`} data-ready={ready} draggable={false}
      onLoad={e => { setReady(true); onLoad?.(e); }} />
  );
}
