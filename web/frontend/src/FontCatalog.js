import license_inter from "./fonts/inter-OFL.txt?raw";
import license_manrope from "./fonts/manrope-OFL.txt?raw";
import license_dmsans from "./fonts/dmsans-OFL.txt?raw";
import license_outfit from "./fonts/outfit-OFL.txt?raw";
import license_roboto from "./fonts/roboto-OFL.txt?raw";
import license_opensans from "./fonts/opensans-OFL.txt?raw";
import license_ibmplexsans from "./fonts/ibmplexsans-OFL.txt?raw";
import license_lato from "./fonts/lato-OFL.txt?raw";
import license_lora from "./fonts/lora-OFL.txt?raw";
import license_ebgaramond from "./fonts/ebgaramond-OFL.txt?raw";
import license_cinzel from "./fonts/cinzel-OFL.txt?raw";
import license_jost from "./fonts/jost-OFL.txt?raw";
import license_urbanist from "./fonts/urbanist-OFL.txt?raw";
import license_plusjakartasans from "./fonts/plusjakartasans-OFL.txt?raw";
import license_jetbrainsmono from "./fonts/jetbrainsmono-OFL.txt?raw";
import license_firacode from "./fonts/firacode-OFL.txt?raw";
import license_sourcecodepro from "./fonts/sourcecodepro-OFL.txt?raw";
import license_notosans from "./fonts/notosans-OFL.txt?raw";
import license_notosansdevanagari from "./fonts/notosansdevanagari-OFL.txt?raw";

// The font files and OFL texts are pinned, unmodified upstream Git blobs.
export const fontCatalog=Object.freeze([
  {id:"system",label:"System",group:"Device fonts",stack:"-apple-system,BlinkMacSystemFont,system-ui,sans-serif"},
  {id:"editorial",label:"Editorial",group:"Device fonts",stack:"Georgia,serif"},
  {id:"humanist",label:"Humanist",group:"Device fonts",stack:"Verdana,system-ui,sans-serif"},
  {id:"mono",label:"Monospace",group:"Device fonts",stack:"ui-monospace,monospace"},
  {id:"times_new_roman",label:"Times New Roman",group:"Device fonts",stack:"'Times New Roman',Times,serif"},
  {id:"arial",label:"Arial",group:"Device fonts",stack:"Arial,Helvetica,sans-serif"},
  {id:"georgia",label:"Georgia",group:"Device fonts",stack:"Georgia,serif"},
  {id:"verdana",label:"Verdana",group:"Device fonts",stack:"Verdana,sans-serif"},
  {id:"courier_new",label:"Courier New",group:"Device fonts",stack:"'Courier New',Courier,monospace"},
  {id:"google_inter",label:"Inter",group:"Modern",stack:"\"DZ Inter\",sans-serif",license:license_inter},
  {id:"google_manrope",label:"Manrope",group:"Modern",stack:"\"DZ Manrope\",sans-serif",license:license_manrope},
  {id:"google_dmsans",label:"DM Sans",group:"Modern",stack:"\"DZ DM Sans\",sans-serif",license:license_dmsans},
  {id:"google_outfit",label:"Outfit",group:"Modern",stack:"\"DZ Outfit\",sans-serif",license:license_outfit},
  {id:"google_roboto",label:"Roboto",group:"Professional",stack:"\"DZ Roboto\",sans-serif",license:license_roboto},
  {id:"google_opensans",label:"Open Sans",group:"Professional",stack:"\"DZ Open Sans\",sans-serif",license:license_opensans},
  {id:"google_ibmplexsans",label:"IBM Plex Sans",group:"Professional",stack:"\"DZ IBM Plex Sans\",sans-serif",license:license_ibmplexsans},
  {id:"google_lato",label:"Lato",group:"Professional",stack:"\"DZ Lato\",sans-serif",license:license_lato},
  {id:"google_lora",label:"Lora",group:"Editorial",stack:"\"DZ Lora\",serif",license:license_lora},
  {id:"google_ebgaramond",label:"EB Garamond",group:"Editorial",stack:"\"DZ EB Garamond\",serif",license:license_ebgaramond},
  {id:"google_cinzel",label:"Cinzel",group:"Editorial",stack:"\"DZ Cinzel\",serif",license:license_cinzel},
  {id:"google_jost",label:"Jost",group:"Minimalist",stack:"\"DZ Jost\",sans-serif",license:license_jost},
  {id:"google_urbanist",label:"Urbanist",group:"Minimalist",stack:"\"DZ Urbanist\",sans-serif",license:license_urbanist},
  {id:"google_plusjakartasans",label:"Plus Jakarta Sans",group:"Minimalist",stack:"\"DZ Plus Jakarta Sans\",sans-serif",license:license_plusjakartasans},
  {id:"google_jetbrainsmono",label:"JetBrains Mono",group:"Monospace",stack:"\"DZ JetBrains Mono\",monospace",license:license_jetbrainsmono},
  {id:"google_firacode",label:"Fira Code",group:"Monospace",stack:"\"DZ Fira Code\",monospace",license:license_firacode},
  {id:"google_sourcecodepro",label:"Source Code Pro",group:"Monospace",stack:"\"DZ Source Code Pro\",monospace",license:license_sourcecodepro},
  {id:"google_notosans",label:"Noto Sans",group:"Multilingual",stack:"\"DZ Noto Sans\",sans-serif",license:license_notosans},
  {id:"google_notosansdevanagari",label:"Noto Sans Devanagari",group:"Multilingual",stack:"\"DZ Noto Sans Devanagari\",sans-serif",license:license_notosansdevanagari}
]);
export const fontIds=fontCatalog.map(font=>font.id);
export function fontChoice(id){return fontCatalog.find(font=>font.id===id)||fontCatalog[0];}
