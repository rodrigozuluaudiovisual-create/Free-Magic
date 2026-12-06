import { Slot } from '@radix-ui/react-slot'
import { cva, type VariantProps } from 'class-variance-authority'
import type { ComponentProps } from 'react'
import { cn } from '@/lib/utils'

// Componente no padrão shadcn/ui, adaptado à identidade FREE MAGIC.
const buttonVariants = cva(
  'inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md font-medium transition-colors duration-150 disabled:pointer-events-none disabled:opacity-40 [&_svg]:pointer-events-none [&_svg]:shrink-0 cursor-default',
  {
    variants: {
      variant: {
        primary:
          'bg-accent text-white shadow-[0_0_0_1px_rgb(167_139_250/0.35),0_6px_20px_-6px_rgb(139_92_246/0.6)] hover:bg-accent-strong',
        secondary: 'bg-elevated text-fg border border-line hover:bg-hover hover:border-line-strong',
        ghost: 'text-muted hover:text-fg hover:bg-hover',
        toggle: 'text-muted hover:text-fg hover:bg-hover data-[active=true]:bg-accent-glow data-[active=true]:text-accent-soft',
      },
      size: {
        sm: 'h-7 px-2.5 text-xs [&_svg]:size-3.5',
        md: 'h-8 px-3 text-[13px] [&_svg]:size-4',
        icon: 'size-8 [&_svg]:size-4',
        'icon-sm': 'size-7 [&_svg]:size-3.5',
      },
    },
    defaultVariants: { variant: 'secondary', size: 'md' },
  },
)

export interface ButtonProps extends ComponentProps<'button'>, VariantProps<typeof buttonVariants> {
  asChild?: boolean
}

export function Button({ className, variant, size, asChild = false, type = 'button', ...props }: ButtonProps) {
  const Comp = asChild ? Slot : 'button'
  return <Comp type={asChild ? undefined : type} className={cn(buttonVariants({ variant, size }), className)} {...props} />
}
