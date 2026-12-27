using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

internal static class ScenarioToolLauncher
{
    private const string PythonEnvironmentVariable = "SCENARIO_TOOL_PYTHON";

    [STAThread]
    private static int Main()
    {
        string root = Path.GetFullPath(AppDomain.CurrentDomain.BaseDirectory);
        string script = Path.Combine(root, "run_gui.py");
        if (!File.Exists(script))
        {
            ShowError("未找到 GUI 启动脚本：\n" + script);
            return 2;
        }

        string python = FindPython(root);
        if (python == null)
        {
            ShowError(
                "未找到可用的 Python。\n\n" +
                "默认检查 D:\\python，并支持通过环境变量 " +
                PythonEnvironmentVariable + " 指定 Python 路径。"
            );
            return 3;
        }

        try
        {
            ProcessStartInfo startInfo = new ProcessStartInfo();
            startInfo.FileName = python;
            startInfo.Arguments = "-B " + Quote(script);
            startInfo.WorkingDirectory = root;
            startInfo.UseShellExecute = false;
            startInfo.CreateNoWindow = true;
            startInfo.WindowStyle = ProcessWindowStyle.Hidden;
            startInfo.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            Process.Start(startInfo);
            return 0;
        }
        catch (Exception exception)
        {
            ShowError("GUI 启动失败：\n" + exception.Message);
            return 4;
        }
    }

    private static string FindPython(string root)
    {
        string configured = Environment.GetEnvironmentVariable(
            PythonEnvironmentVariable
        );
        string[] candidates = new string[]
        {
            configured,
            Path.Combine(root, ".venv", "Scripts", "pythonw.exe"),
            @"D:\python\pythonw.exe",
            @"D:\python\python.exe",
            FindOnPath("pythonw.exe"),
            FindOnPath("python.exe")
        };

        foreach (string candidate in candidates)
        {
            if (!String.IsNullOrWhiteSpace(candidate) && File.Exists(candidate))
            {
                return Path.GetFullPath(candidate);
            }
        }
        return null;
    }

    private static string FindOnPath(string fileName)
    {
        string pathValue = Environment.GetEnvironmentVariable("PATH") ?? "";
        foreach (string directory in pathValue.Split(Path.PathSeparator))
        {
            if (String.IsNullOrWhiteSpace(directory))
            {
                continue;
            }
            try
            {
                string candidate = Path.Combine(directory.Trim(), fileName);
                if (File.Exists(candidate))
                {
                    return candidate;
                }
            }
            catch
            {
                // Ignore malformed PATH entries and continue searching.
            }
        }
        return null;
    }

    private static string Quote(string value)
    {
        return "\"" + value.Replace("\"", "\\\"") + "\"";
    }

    private static void ShowError(string message)
    {
        MessageBox.Show(
            message,
            "Scenario Tool",
            MessageBoxButtons.OK,
            MessageBoxIcon.Error
        );
    }
}
