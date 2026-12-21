using System;
using System.IO;
using System.Text;
using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Events;
using Autodesk.Revit.UI;

namespace LowLife
{
    // Registered only in the private directory of one journal playback.
    public class FastTransfer : IExternalApplication
    {
        private static readonly string Root =
            Path.GetDirectoryName(typeof(FastTransfer).Assembly.Location);

        public Result OnStartup(UIControlledApplication app)
        {
            app.ControlledApplication.ApplicationInitialized += Run;
            return Result.Succeeded;
        }

        public Result OnShutdown(UIControlledApplication app)
        {
            app.ControlledApplication.ApplicationInitialized -= Run;
            return Result.Succeeded;
        }

        private static void Run(object sender, ApplicationInitializedEventArgs args)
        {
            try
            {
                string[] job = File.ReadAllLines(Path.Combine(Root, "job.txt"));
                string source = job[0], target = job[1];
                var app = (Autodesk.Revit.ApplicationServices.Application)sender;
                var server = ModelPathUtils.ConvertUserVisiblePathToModelPath(source);
                if (!server.ServerPath || !Path.IsPathRooted(target) ||
                    !target.EndsWith(".rvt", StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("Invalid Revit Server job");

                File.WriteAllText(Path.Combine(Root, "copying"), "");
                app.CopyModel(server, target, false);
                File.WriteAllText(Path.Combine(Root, "copied"), "");
                var file = new FilePath(target);
                int rvt = 0, cad = 0;
                using (var data = TransmissionData.ReadTransmissionData(file))
                {
                    if (data == null) throw new InvalidDataException("Missing TransmissionData");
                    foreach (var id in data.GetAllExternalFileReferenceIds())
                    {
                        var reference = data.GetLastSavedReferenceData(id);
                        if (!IsLink(reference)) continue;
                        if (reference.ExternalFileReferenceType == ExternalFileReferenceType.RevitLink)
                            rvt++;
                        else cad++;
                        // Preserve the saved path, suppress loading on first open.
                        data.SetDesiredReferenceData(id, reference.GetPath(), reference.PathType, false);
                    }
                    data.IsTransmitted = true;
                    TransmissionData.WriteTransmissionData(file, data);
                }
                using (var check = TransmissionData.ReadTransmissionData(file))
                using (var info = BasicFileInfo.Extract(target))
                {
                    if (check == null || !check.IsTransmitted || !info.IsWorkshared || !info.IsCentral)
                        throw new InvalidDataException("Expected a transmitted workshared central model");
                    int verified = 0;
                    foreach (var id in check.GetAllExternalFileReferenceIds())
                    {
                        if (!IsLink(check.GetLastSavedReferenceData(id))) continue;
                        var desired = check.GetDesiredReferenceData(id);
                        if (desired == null || desired.GetLinkedFileStatus() != LinkedFileStatus.Unloaded)
                            throw new InvalidDataException("Link still enabled: " + id);
                        verified++;
                    }
                    if (verified != rvt + cad) throw new InvalidDataException("Link count changed");
                }
                File.WriteAllText(Path.Combine(Root, "verified.txt"), rvt + " " + cad);
            }
            catch (Exception ex)
            {
                File.WriteAllText(Path.Combine(Root, "error.txt"), ex.ToString(), Encoding.UTF8);
            }
        }

        private static bool IsLink(ExternalFileReference reference)
        {
            return reference.ExternalFileReferenceType == ExternalFileReferenceType.RevitLink ||
                   reference.ExternalFileReferenceType == ExternalFileReferenceType.CADLink;
        }
    }
}
