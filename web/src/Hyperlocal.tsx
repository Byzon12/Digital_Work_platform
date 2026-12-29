import { MapPin, ArrowRight } from 'lucide-react'

type Props = {
  employer: boolean
  onFind: () => void
  onPost: () => void
}

export default function Hyperlocal({employer, onFind, onPost}: Props) {
  return <section className="hyperlocal" aria-label="Hyperlocal work">
    <span className="hyperlocal-pin"><MapPin size={24}/></span>
    <div>
      <h2>Hyperlocal work</h2>
      <p>{employer ? 'Post from the workplace to reach workers within 500 metres.' : 'Find on-site jobs within 500 metres of your current location.'}</p>
      {!window.isSecureContext && <small>Browser location needs HTTPS. On the host computer, <a href="http://localhost:5173/">open DWP locally</a>. On Android, use the DWP app.</small>}
    </div>
    <button type="button" onClick={employer ? onPost : onFind}>
      {employer ? 'Post on-site work' : 'Find nearby jobs'} <ArrowRight size={17}/>
    </button>
  </section>
}
