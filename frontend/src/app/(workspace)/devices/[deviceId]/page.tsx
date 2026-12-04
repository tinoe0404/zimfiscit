import { DeviceDetail } from "@/components/device-detail";

export default async function DevicePage({
  params,
}: PageProps<"/devices/[deviceId]">) {
  const { deviceId } = await params;
  return <DeviceDetail deviceId={deviceId} />;
}
