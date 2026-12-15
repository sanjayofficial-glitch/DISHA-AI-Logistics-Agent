import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { Loader2 } from "lucide-react";
import { cn } from "../../lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 rounded-xl text-sm font-semibold whitespace-nowrap transition-all duration-200 select-none min-h-[44px] px-4 py-2.5 disabled:opacity-50 disabled:pointer-events-none focus-ring",
  {
    variants: {
      variant: {
        primary: "bg-disha-600 hover:bg-disha-500 text-white shadow-glow-amber",
        secondary: "bg-ink-800 hover:bg-ink-850 border border-white/10 text-slate-100",
        ghost: "text-slate-300 hover:text-white hover:bg-white/5",
        danger: "bg-red-500/15 hover:bg-red-500/25 text-red-400 border border-red-500/30",
      },
      size: {
        sm: "min-h-[36px] px-3 py-1.5 text-xs rounded-lg",
        md: "min-h-[44px] px-4 py-2.5",
        icon: "min-h-[44px] w-[44px] p-0",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "md",
    },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  isLoading?: boolean;
  asChild?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, isLoading, asChild, disabled, children, ...props }, ref) => {
    const Comp = asChild ? Slot : "button";
    return (
      <Comp
        ref={ref}
        className={cn(buttonVariants({ variant, size, className }))}
        disabled={disabled || isLoading}
        {...props}
      >
        {isLoading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
        {children}
      </Comp>
    );
  },
);
Button.displayName = "Button";
