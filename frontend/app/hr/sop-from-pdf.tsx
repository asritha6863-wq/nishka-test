import React, { useState, useRef } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  ActivityIndicator,
  Alert,
  Platform,
  TextInput,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import Colors from '../../constants/Colors';
import { useAuthStore } from '../../store/authStore';
import { sopAPI } from '../../services/api';
import * as DocumentPicker from 'expo-document-picker';

const CATEGORIES = [
  { key: 'store_operations', label: 'Store Operations' },
  { key: 'sales', label: 'Sales' },
  { key: 'inventory', label: 'Inventory' },
  { key: 'security', label: 'Security' },
  { key: 'finance', label: 'Finance' },
  { key: 'hr', label: 'HR' },
  { key: 'customer_service', label: 'Customer Service' },
];

const DEPARTMENTS = [
  'Retail', 'Sales', 'Inventory', 'Security', 'Finance', 'HR', 
  'Customer Service', 'Operations', 'Warehouse', 'Head Office'
];

interface SOPStep {
  step_no: number;
  step_title: string;
  step_description: string;
}

interface GeneratedSOP {
  sop_code: string;
  title: string;
  category: string;
  department: string;
  country_scope: string;
  description: string;
  steps: SOPStep[];
  roles_applicable: string[];
  status: string;
  version: string;
  key_points?: string[];
  estimated_time?: string;
}

export default function SOPFromPDFPage() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const fileInputRef = useRef<HTMLInputElement>(null);
  
  const [selectedFile, setSelectedFile] = useState<any>(null);
  const [category, setCategory] = useState('store_operations');
  const [department, setDepartment] = useState('Operations');
  const [processing, setProcessing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [generatedSOP, setGeneratedSOP] = useState<GeneratedSOP | null>(null);
  const [extractedText, setExtractedText] = useState<string>('');
  const [error, setError] = useState<string>('');
  
  // State for editing the generated SOP
  const [editedSOP, setEditedSOP] = useState<GeneratedSOP | null>(null);

  const handleFilePick = async () => {
    try {
      if (Platform.OS === 'web') {
        // For web, trigger the hidden file input
        fileInputRef.current?.click();
      } else {
        // For mobile, use document picker
        const result = await DocumentPicker.getDocumentAsync({
          type: 'application/pdf',
          copyToCacheDirectory: true,
        });
        
        if (!result.canceled && result.assets && result.assets.length > 0) {
          const file = result.assets[0];
          setSelectedFile({
            name: file.name,
            uri: file.uri,
            type: 'application/pdf',
            size: file.size,
          });
          setGeneratedSOP(null);
          setExtractedText('');
          setError('');
        }
      }
    } catch (err: any) {
      console.error('File pick error:', err);
      Alert.alert('Error', 'Failed to select file');
    }
  };

  const handleWebFileChange = (event: any) => {
    const file = event.target.files?.[0];
    if (file) {
      if (!file.name.toLowerCase().endsWith('.pdf')) {
        Alert.alert('Error', 'Please select a PDF file');
        return;
      }
      setSelectedFile(file);
      setGeneratedSOP(null);
      setExtractedText('');
      setError('');
    }
  };

  const processFile = async () => {
    if (!selectedFile) {
      Alert.alert('Error', 'Please select a PDF file first');
      return;
    }

    setProcessing(true);
    setError('');
    
    try {
      const response = await sopAPI.generateFromPDF(
        selectedFile,
        category,
        department,
        user?.employee_id || 'HR001'
      );
      
      if (response.data.success) {
        setGeneratedSOP(response.data.sop_draft);
        setEditedSOP(response.data.sop_draft);
        setExtractedText(response.data.extracted_text_preview || '');
      } else {
        setError(response.data.message || 'Failed to process PDF');
        if (response.data.extracted_text) {
          setExtractedText(response.data.extracted_text);
        }
      }
    } catch (err: any) {
      console.error('Process error:', err);
      setError(err.response?.data?.detail || err.message || 'Failed to process PDF');
    } finally {
      setProcessing(false);
    }
  };

  const saveSOP = async () => {
    if (!editedSOP) return;
    
    // Ensure all required fields are present
    const sopToSave = {
      ...editedSOP,
      sop_code: editedSOP.sop_code || `SOP-${Date.now()}`,
      title: editedSOP.title || 'Untitled SOP',
      category: editedSOP.category || category,
      department: editedSOP.department || department,
      description: editedSOP.description || '',
      steps: editedSOP.steps || [],
      status: 'draft',
      roles_applicable: editedSOP.roles_applicable || ['all'],
      created_by: user?.employee_id || 'HR001',
    };
    
    setSaving(true);
    try {
      const response = await sopAPI.saveGeneratedSOP(sopToSave);
      Alert.alert(
        'Success',
        'SOP saved successfully! You can now edit it further or submit for approval.',
        [
          {
            text: 'View SOP',
            onPress: () => router.push(`/hr/sop-edit?sop_code=${response.data.sop?.sop_code || sopToSave.sop_code}`),
          },
          {
            text: 'Create Another',
            onPress: () => {
              setSelectedFile(null);
              setGeneratedSOP(null);
              setEditedSOP(null);
              setExtractedText('');
              setError('');
            },
          },
        ]
      );
    } catch (err: any) {
      console.error('Save error:', err);
      Alert.alert('Error', err.response?.data?.detail || 'Failed to save SOP. Please try again.');
    } finally {
      setSaving(false);
    }
  };

  const updateStep = (index: number, field: 'step_title' | 'step_description', value: string) => {
    if (!editedSOP) return;
    const newSteps = [...editedSOP.steps];
    newSteps[index] = { ...newSteps[index], [field]: value };
    setEditedSOP({ ...editedSOP, steps: newSteps });
  };

  const removeStep = (index: number) => {
    if (!editedSOP || editedSOP.steps.length <= 1) return;
    const newSteps = editedSOP.steps.filter((_, i) => i !== index);
    // Renumber steps
    newSteps.forEach((step, i) => step.step_no = i + 1);
    setEditedSOP({ ...editedSOP, steps: newSteps });
  };

  const addStep = () => {
    if (!editedSOP) return;
    const newStep: SOPStep = {
      step_no: editedSOP.steps.length + 1,
      step_title: '',
      step_description: '',
    };
    setEditedSOP({ ...editedSOP, steps: [...editedSOP.steps, newStep] });
  };

  return (
    <SafeAreaView style={styles.container}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity onPress={() => router.back()} style={styles.backButton} data-testid="back-button">
          <Ionicons name="arrow-back" size={24} color={Colors.textPrimary} />
        </TouchableOpacity>
        <Text style={styles.headerTitle}>Generate SOP from PDF</Text>
        <View style={{ width: 40 }} />
      </View>

      <ScrollView style={styles.scrollView} contentContainerStyle={{ paddingBottom: 100 }}>
        {/* Upload Section */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Upload Document</Text>
          <Text style={styles.sectionSubtitle}>
            Upload a PDF document containing your procedure, and our AI will automatically structure it into an SOP format.
          </Text>
          
          {/* Hidden file input for web */}
          {Platform.OS === 'web' && (
            <input
              ref={fileInputRef as any}
              type="file"
              accept=".pdf,application/pdf"
              onChange={handleWebFileChange}
              style={{ display: 'none' }}
            />
          )}

          <TouchableOpacity 
            style={styles.uploadBox}
            onPress={handleFilePick}
            disabled={processing}
            data-testid="upload-pdf-button"
          >
            {selectedFile ? (
              <View style={styles.selectedFileContainer}>
                <Ionicons name="document-text" size={40} color={Colors.primary} />
                <Text style={styles.fileName}>{selectedFile.name}</Text>
                <Text style={styles.fileSize}>
                  {selectedFile.size ? `${(selectedFile.size / 1024).toFixed(1)} KB` : 'PDF File'}
                </Text>
                <Text style={styles.tapToChange}>Tap to change file</Text>
              </View>
            ) : (
              <View style={styles.uploadPlaceholder}>
                <Ionicons name="cloud-upload-outline" size={48} color={Colors.textSecondary} />
                <Text style={styles.uploadText}>Tap to select PDF file</Text>
                <Text style={styles.uploadHint}>Maximum 10MB</Text>
              </View>
            )}
          </TouchableOpacity>
        </View>

        {/* Configuration Section */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>SOP Configuration</Text>
          
          {/* Category Selection */}
          <View style={styles.fieldContainer}>
            <Text style={styles.fieldLabel}>Category</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.chipScrollView}>
              {CATEGORIES.map((cat) => (
                <TouchableOpacity
                  key={cat.key}
                  style={[styles.chip, category === cat.key && styles.chipSelected]}
                  onPress={() => setCategory(cat.key)}
                  data-testid={`category-${cat.key}`}
                >
                  <Text style={[styles.chipText, category === cat.key && styles.chipTextSelected]}>
                    {cat.label}
                  </Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          </View>

          {/* Department Selection */}
          <View style={styles.fieldContainer}>
            <Text style={styles.fieldLabel}>Department</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.chipScrollView}>
              {DEPARTMENTS.map((dept) => (
                <TouchableOpacity
                  key={dept}
                  style={[styles.chip, department === dept && styles.chipSelected]}
                  onPress={() => setDepartment(dept)}
                  data-testid={`department-${dept}`}
                >
                  <Text style={[styles.chipText, department === dept && styles.chipTextSelected]}>
                    {dept}
                  </Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          </View>
        </View>

        {/* Process Button */}
        {selectedFile && !generatedSOP && (
          <View style={styles.section}>
            <TouchableOpacity
              style={[styles.processButton, processing && styles.buttonDisabled]}
              onPress={processFile}
              disabled={processing}
              data-testid="process-pdf-button"
            >
              {processing ? (
                <>
                  <ActivityIndicator color="#fff" size="small" />
                  <Text style={styles.processButtonText}>Processing with AI...</Text>
                </>
              ) : (
                <>
                  <Ionicons name="sparkles" size={20} color="#fff" />
                  <Text style={styles.processButtonText}>Generate SOP</Text>
                </>
              )}
            </TouchableOpacity>
            {processing && (
              <Text style={styles.processingHint}>
                AI is analyzing your document and structuring it into an SOP. This may take up to a minute...
              </Text>
            )}
          </View>
        )}

        {/* Error Display */}
        {error && (
          <View style={styles.section}>
            <View style={styles.errorBox}>
              <Ionicons name="alert-circle" size={24} color="#ef4444" />
              <Text style={styles.errorText}>{error}</Text>
            </View>
            {extractedText && (
              <View style={styles.extractedTextBox}>
                <Text style={styles.extractedTextLabel}>Extracted Text (for manual creation):</Text>
                <Text style={styles.extractedText} numberOfLines={10}>{extractedText}</Text>
              </View>
            )}
          </View>
        )}

        {/* Generated SOP Preview & Edit */}
        {editedSOP && (
          <View style={styles.section}>
            <View style={styles.generatedHeader}>
              <View style={styles.successBadge}>
                <Ionicons name="checkmark-circle" size={20} color="#10b981" />
                <Text style={styles.successBadgeText}>SOP Generated</Text>
              </View>
              <Text style={styles.sopCode}>{editedSOP.sop_code}</Text>
            </View>

            {/* Title */}
            <View style={styles.fieldContainer}>
              <Text style={styles.fieldLabel}>Title</Text>
              <TextInput
                style={styles.input}
                value={editedSOP.title}
                onChangeText={(text) => setEditedSOP({ ...editedSOP, title: text })}
                placeholder="SOP Title"
                data-testid="sop-title-input"
              />
            </View>

            {/* Description */}
            <View style={styles.fieldContainer}>
              <Text style={styles.fieldLabel}>Description</Text>
              <TextInput
                style={[styles.input, styles.textArea]}
                value={editedSOP.description}
                onChangeText={(text) => setEditedSOP({ ...editedSOP, description: text })}
                placeholder="SOP Description"
                multiline
                numberOfLines={3}
                data-testid="sop-description-input"
              />
            </View>

            {/* Key Points */}
            {editedSOP.key_points && editedSOP.key_points.length > 0 && (
              <View style={styles.fieldContainer}>
                <Text style={styles.fieldLabel}>Key Points</Text>
                <View style={styles.keyPointsList}>
                  {editedSOP.key_points.map((point, index) => (
                    <View key={index} style={styles.keyPointItem}>
                      <Ionicons name="checkmark-circle-outline" size={16} color={Colors.primary} />
                      <Text style={styles.keyPointText}>{point}</Text>
                    </View>
                  ))}
                </View>
              </View>
            )}

            {/* Steps */}
            <View style={styles.fieldContainer}>
              <View style={styles.stepsHeader}>
                <Text style={styles.fieldLabel}>Steps ({editedSOP.steps.length})</Text>
                <TouchableOpacity onPress={addStep} style={styles.addStepButton} data-testid="add-step-button">
                  <Ionicons name="add-circle-outline" size={20} color={Colors.primary} />
                  <Text style={styles.addStepText}>Add Step</Text>
                </TouchableOpacity>
              </View>

              {editedSOP.steps.map((step, index) => (
                <View key={index} style={styles.stepCard}>
                  <View style={styles.stepHeader}>
                    <View style={styles.stepNumber}>
                      <Text style={styles.stepNumberText}>{step.step_no}</Text>
                    </View>
                    {editedSOP.steps.length > 1 && (
                      <TouchableOpacity 
                        onPress={() => removeStep(index)} 
                        style={styles.removeStepButton}
                        data-testid={`remove-step-${index}`}
                      >
                        <Ionicons name="trash-outline" size={18} color="#ef4444" />
                      </TouchableOpacity>
                    )}
                  </View>
                  <TextInput
                    style={styles.stepTitleInput}
                    value={step.step_title}
                    onChangeText={(text) => updateStep(index, 'step_title', text)}
                    placeholder="Step Title"
                    data-testid={`step-title-${index}`}
                  />
                  <TextInput
                    style={[styles.stepDescInput, styles.textArea]}
                    value={step.step_description}
                    onChangeText={(text) => updateStep(index, 'step_description', text)}
                    placeholder="Step Description"
                    multiline
                    numberOfLines={2}
                    data-testid={`step-description-${index}`}
                  />
                </View>
              ))}
            </View>

            {/* Save Button */}
            <TouchableOpacity
              style={[styles.saveButton, saving && styles.buttonDisabled]}
              onPress={saveSOP}
              disabled={saving}
              data-testid="save-sop-button"
            >
              {saving ? (
                <>
                  <ActivityIndicator color="#fff" size="small" />
                  <Text style={styles.saveButtonText}>Saving...</Text>
                </>
              ) : (
                <>
                  <Ionicons name="save-outline" size={20} color="#fff" />
                  <Text style={styles.saveButtonText}>Save SOP as Draft</Text>
                </>
              )}
            </TouchableOpacity>
            <Text style={styles.saveHint}>
              The SOP will be saved as a draft. You can then submit it for approval.
            </Text>
          </View>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: Colors.background,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: Colors.cardBackground,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  backButton: {
    width: 40,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
  },
  headerTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: Colors.textPrimary,
  },
  scrollView: {
    flex: 1,
  },
  section: {
    padding: 16,
    borderBottomWidth: 1,
    borderBottomColor: Colors.border,
  },
  sectionTitle: {
    fontSize: 17,
    fontWeight: '700',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  sectionSubtitle: {
    fontSize: 14,
    color: Colors.textSecondary,
    marginBottom: 16,
    lineHeight: 20,
  },
  uploadBox: {
    borderWidth: 2,
    borderStyle: 'dashed',
    borderColor: Colors.border,
    borderRadius: 12,
    padding: 24,
    alignItems: 'center',
    backgroundColor: Colors.cardBackground,
  },
  uploadPlaceholder: {
    alignItems: 'center',
  },
  uploadText: {
    fontSize: 15,
    color: Colors.textSecondary,
    marginTop: 12,
  },
  uploadHint: {
    fontSize: 12,
    color: Colors.textDisabled,
    marginTop: 4,
  },
  selectedFileContainer: {
    alignItems: 'center',
  },
  fileName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginTop: 12,
    textAlign: 'center',
  },
  fileSize: {
    fontSize: 13,
    color: Colors.textSecondary,
    marginTop: 4,
  },
  tapToChange: {
    fontSize: 12,
    color: Colors.primary,
    marginTop: 8,
  },
  fieldContainer: {
    marginBottom: 16,
  },
  fieldLabel: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  chipScrollView: {
    flexDirection: 'row',
  },
  chip: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 20,
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    marginRight: 8,
  },
  chipSelected: {
    backgroundColor: Colors.primary,
    borderColor: Colors.primary,
  },
  chipText: {
    fontSize: 13,
    color: Colors.textSecondary,
  },
  chipTextSelected: {
    color: '#fff',
    fontWeight: '600',
  },
  processButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.primary,
    paddingVertical: 14,
    borderRadius: 10,
    gap: 8,
  },
  processButtonText: {
    fontSize: 16,
    fontWeight: '600',
    color: '#fff',
  },
  buttonDisabled: {
    opacity: 0.6,
  },
  processingHint: {
    fontSize: 13,
    color: Colors.textSecondary,
    textAlign: 'center',
    marginTop: 12,
    fontStyle: 'italic',
  },
  errorBox: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#fef2f2',
    padding: 12,
    borderRadius: 8,
    gap: 10,
  },
  errorText: {
    flex: 1,
    fontSize: 14,
    color: '#dc2626',
  },
  extractedTextBox: {
    marginTop: 12,
    padding: 12,
    backgroundColor: Colors.cardBackground,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  extractedTextLabel: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.textSecondary,
    marginBottom: 8,
  },
  extractedText: {
    fontSize: 12,
    color: Colors.textSecondary,
    lineHeight: 18,
  },
  generatedHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 16,
  },
  successBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#d1fae5',
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 20,
    gap: 4,
  },
  successBadgeText: {
    fontSize: 13,
    fontWeight: '600',
    color: '#059669',
  },
  sopCode: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textSecondary,
    fontFamily: Platform.OS === 'ios' ? 'Courier' : 'monospace',
  },
  input: {
    backgroundColor: Colors.cardBackground,
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 15,
    color: Colors.textPrimary,
  },
  textArea: {
    minHeight: 80,
    textAlignVertical: 'top',
  },
  keyPointsList: {
    gap: 8,
  },
  keyPointItem: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 8,
    backgroundColor: Colors.cardBackground,
    padding: 10,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  keyPointText: {
    flex: 1,
    fontSize: 14,
    color: Colors.textPrimary,
    lineHeight: 20,
  },
  stepsHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  addStepButton: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  addStepText: {
    fontSize: 14,
    color: Colors.primary,
    fontWeight: '500',
  },
  stepCard: {
    backgroundColor: Colors.cardBackground,
    borderRadius: 10,
    padding: 12,
    marginBottom: 12,
    borderWidth: 1,
    borderColor: Colors.border,
  },
  stepHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 10,
  },
  stepNumber: {
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: Colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepNumberText: {
    color: '#fff',
    fontSize: 14,
    fontWeight: '700',
  },
  removeStepButton: {
    padding: 4,
  },
  stepTitleInput: {
    backgroundColor: '#f9fafb',
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 6,
    paddingHorizontal: 10,
    paddingVertical: 8,
    fontSize: 14,
    fontWeight: '600',
    color: Colors.textPrimary,
    marginBottom: 8,
  },
  stepDescInput: {
    backgroundColor: '#f9fafb',
    borderWidth: 1,
    borderColor: Colors.border,
    borderRadius: 6,
    paddingHorizontal: 10,
    paddingVertical: 8,
    fontSize: 14,
    color: Colors.textPrimary,
    minHeight: 60,
    textAlignVertical: 'top',
  },
  saveButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#10b981',
    paddingVertical: 14,
    borderRadius: 10,
    gap: 8,
    marginTop: 8,
  },
  saveButtonText: {
    fontSize: 16,
    fontWeight: '600',
    color: '#fff',
  },
  saveHint: {
    fontSize: 12,
    color: Colors.textSecondary,
    textAlign: 'center',
    marginTop: 8,
  },
});
