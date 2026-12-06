import { DeviceDetail } from "@/components/device-detail";

export default async function DevicePage({
  params,
}: PageProps<"/devices/[deviceId]">) {
  const { deviceId } = await params;
  return <DeviceDetail key={deviceId} deviceId={deviceId} />;
}
