import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, CheckCircle2, FileText, Printer, QrCode } from "lucide-react";

export function HomePage() {
  const [shopCode, setShopCode] = useState("");
  const [codeError, setCodeError] = useState("");
  const [previewColor, setPreviewColor] = useState("BW");
  const [previewDuplex, setPreviewDuplex] = useState("DOUBLE");
  const navigate = useNavigate();

  function handleOpenShop(e) {
    e.preventDefault();
    const cleaned = shopCode.trim().toUpperCase();
    if (!cleaned) {
      setCodeError("Enter a shop code such as SHOP1001 to open its print counter.");
      return;
    }
    setCodeError("");
    navigate(`/shop/${cleaned}`);
  }

  const samplePerPage = previewColor === "COLOR" ? 10 : 2;
  const sampleSidedFee = previewDuplex === "DOUBLE" ? 0 : 0;
  const sampleTotal = (12 * samplePerPage + sampleSidedFee).toFixed(2);

  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6 sm:py-16">
      <section className="sp-enter grid gap-10 lg:grid-cols-12 lg:items-center">
        <div className="lg:col-span-6">
          <h1 className="text-3xl font-bold tracking-tight text-[#14171d] sm:text-[42px] sm:leading-[1.12]">
            Send PDFs straight from a customer&apos;s phone to your counter printer.
          </h1>
          <p className="mt-4 max-w-xl text-base leading-relaxed text-[#4b5262]">
            Built for print shops, xerox counters, and campus copy desks. Customers scan your counter QR code, pick pages and paper size, settle a verified demo order, and route the job straight to your Windows Print Agent.
          </p>

          <form onSubmit={handleOpenShop} className="mt-7 max-w-lg">
            <label htmlFor="shop-code-input" className="block text-xs font-semibold uppercase tracking-wider text-[#4b5262]">
              Open a shop print counter
            </label>
            <div className="mt-2 flex flex-col gap-2.5 sm:flex-row">
              <input
                id="shop-code-input"
                type="text"
                value={shopCode}
                onChange={(e) => {
                  setShopCode(e.target.value);
                  if (codeError) setCodeError("");
                }}
                placeholder="SHOP1001"
                className="min-h-[46px] flex-1 rounded-lg border border-[#c8c2b4] bg-white px-4 py-2.5 font-mono text-sm font-medium uppercase text-[#14171d] placeholder:normal-case placeholder:font-sans placeholder:text-[#9ca3af] focus:border-[#0f4c81] focus:outline-none"
              />
              <button
                type="submit"
                className="inline-flex min-h-[46px] items-center justify-center gap-2 rounded-lg bg-[#0f4c81] px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-[#0a3861]"
              >
                Open Counter
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
            {codeError && <p className="mt-2 text-xs font-medium text-[#b91c1c]">{codeError}</p>}
          </form>

          <div className="mt-6 flex flex-wrap items-center gap-3">
            <Link
              to="/register-shop"
              className="inline-flex min-h-[44px] items-center rounded-lg border border-[#c8c2b4] bg-white px-4 py-2 text-sm font-semibold text-[#14171d] transition hover:bg-[#ede9df]/60"
            >
              Register a Print Shop
            </Link>
            <Link
              to="/register-customer"
              className="inline-flex min-h-[44px] items-center rounded-lg border border-transparent px-3 py-2 text-sm font-semibold text-[#0f4c81] hover:underline"
            >
              Create Customer Account
            </Link>
          </div>
        </div>

        {/* Live Print Ticket Specimen */}
        <div className="lg:col-span-6">
          <div className="rounded-xl border border-[#dfdbd0] bg-white shadow-sm">
            <div className="flex items-center justify-between border-b border-[#dfdbd0] bg-[#ede9df]/55 px-5 py-3">
              <div className="flex items-center gap-2">
                <QrCode className="h-4 w-4 text-[#0f4c81]" />
                <span className="font-mono text-xs font-semibold text-[#14171d]">SHOP1001 · Counter Ticket</span>
              </div>
              <span className="inline-flex items-center gap-1.5 rounded-md border border-[#bbf7d0] bg-[#dcfce7] px-2 py-0.5 font-mono text-[11px] font-semibold text-[#166534]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#16a34a]" />
                AGENT ONLINE
              </span>
            </div>

            <div className="p-5 space-y-4">
              <div className="flex items-center justify-between rounded-lg border border-[#dfdbd0] bg-[#f6f4ee] px-3.5 py-2.5">
                <div className="flex items-center gap-2.5 min-w-0">
                  <FileText className="h-4 w-4 shrink-0 text-[#0f4c81]" />
                  <span className="truncate text-sm font-semibold text-[#14171d]">lab_report_final.pdf</span>
                </div>
                <span className="shrink-0 font-mono text-xs text-[#4b5262]">12 pages · A4</span>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <span className="block text-[11px] font-semibold uppercase tracking-wider text-[#6b7280]">
                    Ink Mode
                  </span>
                  <div className="mt-1.5 grid grid-cols-2 gap-1.5 rounded-lg border border-[#dfdbd0] bg-[#f6f4ee] p-1">
                    <button
                      type="button"
                      onClick={() => setPreviewColor("BW")}
                      className={`min-h-[36px] rounded-md text-xs font-semibold transition ${
                        previewColor === "BW" ? "bg-white text-[#14171d] shadow-2xs" : "text-[#4b5262]"
                      }`}
                    >
                      B&amp;W
                    </button>
                    <button
                      type="button"
                      onClick={() => setPreviewColor("COLOR")}
                      className={`min-h-[36px] rounded-md text-xs font-semibold transition ${
                        previewColor === "COLOR" ? "bg-white text-[#14171d] shadow-2xs" : "text-[#4b5262]"
                      }`}
                    >
                      Color
                    </button>
                  </div>
                </div>

                <div>
                  <span className="block text-[11px] font-semibold uppercase tracking-wider text-[#6b7280]">
                    Sides
                  </span>
                  <div className="mt-1.5 grid grid-cols-2 gap-1.5 rounded-lg border border-[#dfdbd0] bg-[#f6f4ee] p-1">
                    <button
                      type="button"
                      onClick={() => setPreviewDuplex("SINGLE")}
                      className={`min-h-[36px] rounded-md text-xs font-semibold transition ${
                        previewDuplex === "SINGLE" ? "bg-white text-[#14171d] shadow-2xs" : "text-[#4b5262]"
                      }`}
                    >
                      Single
                    </button>
                    <button
                      type="button"
                      onClick={() => setPreviewDuplex("DOUBLE")}
                      className={`min-h-[36px] rounded-md text-xs font-semibold transition ${
                        previewDuplex === "DOUBLE" ? "bg-white text-[#14171d] shadow-2xs" : "text-[#4b5262]"
                      }`}
                    >
                      Double
                    </button>
                  </div>
                </div>
              </div>

              <div className="border-t border-dashed border-[#c8c2b4] pt-3 text-sm">
                <div className="flex justify-between text-[#4b5262]">
                  <span>12 pages × 1 copy @ INR {samplePerPage.toFixed(2)}/pg</span>
                  <span className="font-mono tabular-nums">INR {sampleTotal}</span>
                </div>
                <div className="mt-2 flex items-baseline justify-between">
                  <span className="font-semibold text-[#14171d]">Authoritative Server Quote</span>
                  <span className="font-mono text-xl font-bold tabular-nums text-[#0f4c81]">INR {sampleTotal}</span>
                </div>
              </div>

              <div className="flex items-center justify-between rounded-lg bg-[#eaf1f8] px-3.5 py-2.5 text-xs text-[#0f4c81]">
                <span className="flex items-center gap-2 font-medium">
                  <Printer className="h-4 w-4" />
                  Dispatches only after Demo Payment verification
                </span>
                <CheckCircle2 className="h-4 w-4 shrink-0" />
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Press Workflow Rail */}
      <section className="mt-14 border-t border-[#dfdbd0] pt-10">
        <h2 className="text-lg font-bold text-[#14171d]">How a print job moves from phone to paper</h2>
        <div className="mt-5 grid gap-6 md:grid-cols-3">
          <div className="border-t-2 border-[#0f4c81] pt-3">
            <div className="font-mono text-xs font-semibold text-[#0f4c81]">STEP 1 · SHOP QR</div>
            <h3 className="mt-1 text-base font-bold text-[#14171d]">Scan &amp; Upload PDF</h3>
            <p className="mt-1.5 text-sm leading-relaxed text-[#4b5262]">
              Each shop gets a unique Shop Code and downloadable PNG QR linked to its active printer capabilities and page rates.
            </p>
          </div>
          <div className="border-t-2 border-[#0f4c81] pt-3">
            <div className="font-mono text-xs font-semibold text-[#0f4c81]">STEP 2 · VERIFIED ORDER</div>
            <h3 className="mt-1 text-base font-bold text-[#14171d]">Server Quote &amp; Demo Pay</h3>
            <p className="mt-1.5 text-sm leading-relaxed text-[#4b5262]">
              PyMuPDF checks page counts and ranges on the server. A print job enters the queue only when Demo Payment succeeds.
            </p>
          </div>
          <div className="border-t-2 border-[#0f4c81] pt-3">
            <div className="font-mono text-xs font-semibold text-[#0f4c81]">STEP 3 · OUTBOUND AGENT</div>
            <h3 className="mt-1 text-base font-bold text-[#14171d]">Windows Spooler Dispatch</h3>
            <p className="mt-1.5 text-sm leading-relaxed text-[#4b5262]">
              The shop PC polls outbound with a device token, claims one locked job at a time, and sends GDI/DEVMODE output to the printer.
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
