import { Moon, Sun } from 'lucide-react'

interface ThemeToggleProps {
  currentTheme?: 'light' | 'dark'
  onThemeChange?: (theme: 'light' | 'dark') => void
}

export const ThemeToggle = ({
  currentTheme = 'light',
  onThemeChange,
}: ThemeToggleProps) => {
  return (
    <div className="bg-gray-200/70 p-1 rounded-xl flex items-center text-xs">
      <button
        type="button"
        onClick={() => onThemeChange?.('light')}
        className={`flex-1 flex items-center justify-center gap-2 py-2 rounded-lg font-medium transition ${
          currentTheme === 'light'
            ? 'bg-white text-gray-800 shadow-sm'
            : 'text-gray-500 hover:text-gray-800'
        }`}
      >
        <Sun className="w-3.5 h-3.5" />
        <span>Light</span>
      </button>
      <button
        type="button"
        onClick={() => onThemeChange?.('dark')}
        className={`flex-1 flex items-center justify-center gap-2 py-2 rounded-lg font-medium transition ${
          currentTheme === 'dark'
            ? 'bg-white text-gray-800 shadow-sm'
            : 'text-gray-500 hover:text-gray-800'
        }`}
      >
        <Moon className="w-3.5 h-3.5" />
        <span>Dark</span>
      </button>
    </div>
  )
}
