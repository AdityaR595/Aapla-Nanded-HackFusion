import React, { useState, useEffect } from 'react';
import { Volume2, Eye, Globe, Type } from 'lucide-react';

export default function GovUtilityBar({ lang, setLang }) {
  const [fontScale, setFontScale] = useState(100);
  const [highContrast, setHighContrast] = useState(false);
  const [speaking, setSpeaking] = useState(false);

  useEffect(() => {
    document.documentElement.style.fontSize = `${fontScale}%`;
  }, [fontScale]);

  useEffect(() => {
    document.documentElement.classList.toggle('high-contrast', highContrast);
  }, [highContrast]);

  const handleListen = () => {
    if (!window.speechSynthesis) return;
    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }
    const text =
      'Welcome to Aapla Nanded, the Nanded Intelligent Public Grievance Redressal and Field Operations Portal. Report issues in Marathi, Hindi, or English, track progress, and verify resolution.';
    const utter = new SpeechSynthesisUtterance(text);
    utter.onend = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utter);
  };

  return (
    <div className="bg-[#0B1120] text-slate-300 border-b border-slate-800 text-[11px]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-9 flex items-center justify-between gap-3">
        <span className="hidden sm:inline font-medium">Aapla Nanded</span>

        <div className="ml-auto flex items-center gap-2 sm:gap-3 shrink-0">
          {/* Font Sizing A- A A+ (MoET reference) */}
          <div className="hidden md:flex items-center gap-1 border-r border-slate-700 pr-3">
            <Type className="w-3 h-3 text-slate-400 mr-0.5" />
            <button
              type="button"
              onClick={() => setFontScale((s) => Math.max(90, s - 10))}
              className="px-1 hover:text-white"
              title="Decrease text size"
            >
              A-
            </button>
            <button
              type="button"
              onClick={() => setFontScale(100)}
              className="px-1 font-semibold text-white"
              title="Normal text size"
            >
              A
            </button>
            <button
              type="button"
              onClick={() => setFontScale((s) => Math.min(120, s + 10))}
              className="px-1 hover:text-white"
              title="Increase text size"
            >
              A+
            </button>
          </div>

          {/* High Contrast / Night Vision Toggle */}
          <button
            type="button"
            onClick={() => setHighContrast((v) => !v)}
            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded transition-colors ${
              highContrast ? 'bg-[#B48A3E] text-slate-950 font-semibold' : 'hover:text-white'
            }`}
            title="Toggle High Contrast / Night Vision"
          >
            <Eye className="w-3 h-3" />
            <span className="hidden sm:inline">Contrast</span>
          </button>

          {/* Listen / TTS */}
          <button
            type="button"
            onClick={handleListen}
            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded transition-colors ${
              speaking ? 'bg-teal-600 text-white' : 'hover:text-white'
            }`}
            title="Listen to page summary"
          >
            <Volume2 className="w-3 h-3" />
            <span className="hidden sm:inline">{speaking ? 'Stop' : 'Listen'}</span>
          </button>

          {/* Language Selector */}
          {setLang && (
            <div className="flex items-center gap-1 border-l border-slate-700 pl-2.5">
              <Globe className="w-3 h-3 text-[#B48A3E]" />
              {['en', 'mr', 'hi'].map((code) => (
                <button
                  key={code}
                  type="button"
                  onClick={() => setLang(code)}
                  className={`px-1.5 py-0.5 rounded font-medium transition-colors ${
                    lang === code ? 'bg-[#B48A3E] text-slate-950' : 'text-slate-300 hover:text-white'
                  }`}
                >
                  {code === 'en' ? 'EN' : code === 'mr' ? 'मराठी' : 'हिंदी'}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
