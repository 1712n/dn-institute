import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

export const buttonVariants = cva("inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-full text-sm font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-neutral-600 disabled:pointer-events-none disabled:opacity-40 [&_svg]:size-4 [&_svg]:shrink-0", {
  variants: {
    variant: { default: "bg-neutral-900 text-white hover:bg-neutral-700", outline: "border border-black/15 bg-white/70 text-neutral-800 hover:bg-white", ghost: "text-neutral-600 hover:bg-black/5 hover:text-black" },
    size: { default: "h-11 px-5", sm: "h-9 px-4 text-xs", icon: "size-10" }
  }, defaultVariants: { variant: "default", size: "default" }
});
export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> { asChild?: boolean }
export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, asChild=false, ...props }, ref) => {
  const Comp = asChild ? Slot : "button";
  return <Comp className={cn(buttonVariants({variant,size,className}))} ref={ref} {...props}/>;
});
Button.displayName="Button";
