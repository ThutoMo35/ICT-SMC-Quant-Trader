export const dynamic = "force-dynamic";
export async function GET() {
  return Response.json({
    status: "unconfigured",
    message: "Signed release service is not configured. Automatic updates are unavailable; your installation is unchanged.",
    install_allowed: false
  }, {status: 503, headers: {"Cache-Control": "no-store"}});
}
